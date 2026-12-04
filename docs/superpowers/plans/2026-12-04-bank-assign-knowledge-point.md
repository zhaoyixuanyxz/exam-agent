# 题库详情补一个考点 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 可用区结构化题详情能搜并保存一个标准考点；保存后本题可复刻相似题。

**Architecture:** 搜考点走现有 `GET /api/knowledge-master`。保存走 `PATCH /api/question-bank/{item_id}`，在 `apply_question_patch` 里同时写 `QuestionKnowledgeLink` 与 `knowledge_point_keys_json`（复刻只认后者）。无效 id 400，人话。前端只给 `structured_question` 出补/换入口。

**Tech Stack:** Python 3.11、FastAPI、SQLAlchemy、pytest、React 18、TypeScript、node:test。

**Spec:** `docs/superpowers/specs/2026-12-04-bank-assign-knowledge-point-design.md`

---

## File map

- Create: `backend/tests/test_question_patch_kp.py`
- Create: `frontend/src/utils/bankAssignKp.ts`
- Create: `frontend/src/utils/bankAssignKp.test.ts`
- Modify: `backend/app/services/question_patch.py`
- Modify: `backend/app/models/schemas.py` — `BankItemDTO.question_knowledge_point_name`
- Modify: `backend/app/services/question_bank_query.py` — 填名字
- Modify: `backend/tests/test_question_bank_gate.py` — PATCH 考点后详情有 key
- Modify: `frontend/src/api/client.ts` — `apiPatch`
- Modify: `frontend/src/pages/QuestionBankPage.tsx` — 补/换考点 UI
- Do not：手写新建标准考点；考点说明/练习卷入口；治理页第二套 UI。

---

### Task 1: PATCH 写 key，无效 id 拒绝

**Files:**
- Create: `backend/tests/test_question_patch_kp.py`
- Modify: `backend/app/services/question_patch.py`

- [ ] **Step 1: Write the failing tests**

```python
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import KnowledgePointCanonical, QuestionAsset, QuestionKnowledgeLink
from app.db.sync_session import sync_session
from app.main import app
from app.models.schemas import QuestionAssetPatchRequest
from app.services.question_patch import apply_question_patch


def test_patch_writes_standard_key_and_link():
    with TestClient(app):
        with sync_session() as s:
            kpc = KnowledgePointCanonical(
                id=str(uuid.uuid4()),
                standard_key="kp_sqrt",
                name="二次根式",
                subject="数学",
            )
            qa = QuestionAsset(
                conversation_id="c-kp",
                paper_id="p-kp",
                structured_version=1,
                question_order=1,
                stem="题",
                knowledge_point_keys_json=[],
            )
            s.add_all([kpc, qa])
            s.commit()
            apply_question_patch(
                s,
                qa=qa,
                body=QuestionAssetPatchRequest(knowledge_point_ids=[kpc.id]),
                actor_user_id="u1",
            )
            s.commit()
            s.refresh(qa)
            assert qa.knowledge_point_keys_json == ["kp_sqrt"]
            link = s.scalar(
                select(QuestionKnowledgeLink).where(
                    QuestionKnowledgeLink.question_asset_id == qa.id
                )
            )
            assert link is not None
            assert link.knowledge_point_id == kpc.id


def test_patch_unknown_canonical_raises():
    with TestClient(app):
        with sync_session() as s:
            qa = QuestionAsset(
                conversation_id="c-kp2",
                paper_id="p-kp2",
                structured_version=1,
                question_order=1,
                stem="题",
                knowledge_point_keys_json=["old"],
            )
            s.add(qa)
            s.commit()
            try:
                apply_question_patch(
                    s,
                    qa=qa,
                    body=QuestionAssetPatchRequest(knowledge_point_ids=["missing-id"]),
                    actor_user_id="u1",
                )
                raised = False
            except ValueError as e:
                raised = True
                assert "不在列表里" in str(e)
            assert raised is True
            s.refresh(qa)
            assert qa.knowledge_point_keys_json == ["old"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_question_patch_kp.py -q --tb=short`  
Cwd: `backend/`  
Expected: FAIL（当前未知 id 被 `continue` 吃掉，且不写 `knowledge_point_keys_json`）

- [ ] **Step 3: Write minimal implementation**

In `backend/app/services/question_patch.py`, replace the `knowledge_point_ids` block:

```python
    if body.knowledge_point_ids is not None:
        resolved: list[KnowledgePointCanonical] = []
        for kpid in body.knowledge_point_ids:
            kpc = session.get(KnowledgePointCanonical, str(kpid).strip())
            if kpc is None:
                raise ValueError("这个考点已经不在列表里，请另选一个")
            resolved.append(kpc)
        session.execute(
            delete(QuestionKnowledgeLink).where(QuestionKnowledgeLink.question_asset_id == qa.id)
        )
        keys: list[str] = []
        for kpc in resolved:
            session.add(
                QuestionKnowledgeLink(
                    id=str(uuid.uuid4()),
                    question_asset_id=qa.id,
                    knowledge_point_id=str(kpc.id),
                    raw_key="manual",
                )
            )
            sk = (kpc.standard_key or "").strip()
            if sk:
                keys.append(sk)
        qa.knowledge_point_keys_json = keys
```

Keep existing `review_status` ValueError. Empty `knowledge_point_ids=[]` is allowed: clear links and set keys to `[]`（本窗 UI 不会发空列表）。

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_question_patch_kp.py tests/test_question_bank_gate.py::test_patch_rejects_review_status_and_requires_approved_item -q`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/tests/test_question_patch_kp.py backend/app/services/question_patch.py
git commit -m "fix: write question knowledge keys when patching canonical ids."
```

---

### Task 2: 可用详情带考点显示名

**Files:**
- Modify: `backend/app/models/schemas.py`
- Modify: `backend/app/services/question_bank_query.py`
- Modify: `backend/tests/test_question_bank_gate.py`

- [ ] **Step 1: Write the failing test**

Append to `backend/tests/test_question_bank_gate.py` (reuse `_confirmed_paper` + `approve_item` already in this file):

```python
def test_bank_detail_exposes_question_knowledge_point_name():
    import uuid
    from app.db.models import KnowledgePointCanonical, QuestionAsset
    from app.models.schemas import QuestionAssetPatchRequest
    from app.services.question_patch import apply_question_patch

    with TestClient(app) as client:
        cid, pid = _confirmed_paper(client, n=1)
        client.post(f"/api/conversations/{cid}/papers/{pid}/structured/confirm")
        with sync_session() as s:
            iid = s.scalars(
                select(GovernanceItem.id)
                .join(GovernanceGroup, GovernanceItem.group_id == GovernanceGroup.id)
                .where(
                    GovernanceGroup.paper_id == pid,
                    GovernanceItem.kind == KIND_STRUCTURED,
                )
            ).first()
            qa = s.scalar(select(QuestionAsset).where(QuestionAsset.paper_id == pid))
            kpc = KnowledgePointCanonical(
                id=str(uuid.uuid4()),
                standard_key="kp_named",
                name="有理数",
                subject="数学",
            )
            s.add(kpc)
            approve_item(s, item_id=iid)
            apply_question_patch(
                s,
                qa=qa,
                body=QuestionAssetPatchRequest(knowledge_point_ids=[kpc.id]),
                actor_user_id="u1",
            )
            s.commit()
        det = client.get(f"/api/question-bank/{iid}")
        assert det.status_code == 200
        body = det.json()
        assert body.get("question_knowledge_point_keys") == ["kp_named"]
        assert body.get("question_knowledge_point_name") == "有理数"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_question_bank_gate.py::test_bank_detail_exposes_question_knowledge_point_name -q --tb=short`  
Expected: FAIL（字段缺失或 name 为空）

- [ ] **Step 3: Write minimal implementation**

Add to `BankItemDTO` in `backend/app/models/schemas.py`:

```python
    question_knowledge_point_name: str | None = None
```

In `_bank_item_dto` (`backend/app/services/question_bank_query.py`), after computing `question_knowledge_point_keys`, resolve display name:

```python
    q_keys = (
        [str(k).strip() for k in (qa.knowledge_point_keys_json or []) if str(k).strip()]
        if qa is not None
        else []
    )
    q_name = None
    if qa is not None:
        from app.db.models import KnowledgePointCanonical, QuestionKnowledgeLink
        lid = session.scalar(
            select(QuestionKnowledgeLink.knowledge_point_id).where(
                QuestionKnowledgeLink.question_asset_id == qa.id
            )
        )
        if lid:
            kpc = session.get(KnowledgePointCanonical, lid)
            if kpc is not None:
                q_name = (kpc.name or "").strip() or (kpc.standard_key or "").strip() or None
        if not q_name and q_keys:
            q_name = q_keys[0]
```

Pass `question_knowledge_point_keys=q_keys` and `question_knowledge_point_name=q_name` into `BankItemDTO(...)`. Prefer importing models at file top if already imported; do not duplicate imports if `QuestionKnowledgeLink` is already in the module.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_question_bank_gate.py::test_bank_detail_exposes_question_knowledge_point_name -q`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/models/schemas.py backend/app/services/question_bank_query.py backend/tests/test_question_bank_gate.py
git commit -m "feat: expose knowledge point display name on bank items."
```

---

### Task 3: HTTP 保存后人话 400 与详情刷新

**Files:**
- Modify: `backend/tests/test_question_bank_gate.py`

Existing `PATCH /api/question-bank/{item_id}` already maps `ValueError` to 400. No route change unless 404 message differs.

- [ ] **Step 1: Write the failing test**

```python
def test_patch_unknown_kp_returns_chinese_400():
    with TestClient(app) as client:
        cid, pid = _confirmed_paper(client, n=1)
        client.post(f"/api/conversations/{cid}/papers/{pid}/structured/confirm")
        with sync_session() as s:
            iid = s.scalars(
                select(GovernanceItem.id)
                .join(GovernanceGroup, GovernanceItem.group_id == GovernanceGroup.id)
                .where(
                    GovernanceGroup.paper_id == pid,
                    GovernanceItem.kind == KIND_STRUCTURED,
                )
            ).first()
            approve_item(s, item_id=iid)
            s.commit()
        r = client.patch(
            f"/api/question-bank/{iid}",
            json={"knowledge_point_ids": ["no-such-canonical"]},
        )
        assert r.status_code == 400
        assert "不在列表里" in r.text
        assert "{\"detail\"" not in (r.json().get("detail") or "")
```

If Task 1 already raises, this should PASS as soon as added. If it unexpectedly 200, fix `apply_question_patch` before continuing.

- [ ] **Step 2: Run test**

Run: `python -m pytest tests/test_question_bank_gate.py::test_patch_unknown_kp_returns_chinese_400 -q`  
Expected: PASS

- [ ] **Step 3: Commit**

```bash
git add backend/tests/test_question_bank_gate.py
git commit -m "test: reject unknown knowledge point id on bank patch."
```

---

### Task 4: 前端筛选与空表文案

**Files:**
- Create: `frontend/src/utils/bankAssignKp.ts`
- Create: `frontend/src/utils/bankAssignKp.test.ts`

- [ ] **Step 1: Write the failing tests**

```ts
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  catalogEmptyMessage,
  filterCanonicalByQuery,
  noMatchMessage,
} from "./bankAssignKp.ts";

describe("bankAssignKp", () => {
  const rows = [
    { id: "1", name: "二次根式", standard_key: "kp_sqrt" },
    { id: "2", name: "有理数", standard_key: "kp_rat" },
  ];
  it("filters by name", () => {
    const hit = filterCanonicalByQuery(rows, "根式");
    assert.equal(hit.length, 1);
    assert.equal(hit[0].id, "1");
  });
  it("empty catalog copy", () => {
    assert.match(catalogEmptyMessage, /工作台/);
  });
  it("no match copy", () => {
    assert.match(noMatchMessage, /没有叫这个名字/);
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `node --test src/utils/bankAssignKp.test.ts`  
Cwd: `frontend/`  
Expected: FAIL (module missing)

- [ ] **Step 3: Write minimal implementation**

```ts
export type CanonicalOpt = { id: string; name: string; standard_key: string };

export const catalogEmptyMessage =
  "还没有考点可选用，请先在工作台对任意一套卷做考点分析。";

export const noMatchMessage = "没有叫这个名字的考点";

export function filterCanonicalByQuery(rows: CanonicalOpt[], q: string): CanonicalOpt[] {
  const n = q.trim().toLowerCase();
  if (!n) return rows;
  return rows.filter((r) => {
    const name = (r.name || "").toLowerCase();
    const key = (r.standard_key || "").toLowerCase();
    return name.includes(n) || key.includes(n);
  });
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `node --test src/utils/bankAssignKp.test.ts`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/utils/bankAssignKp.ts frontend/src/utils/bankAssignKp.test.ts
git commit -m "feat: filter canonical knowledge points for bank assign."
```

---

### Task 5: 题库详情补/换考点

**Files:**
- Modify: `frontend/src/api/client.ts`
- Modify: `frontend/src/pages/QuestionBankPage.tsx`

- [ ] **Step 1: Add `apiPatch`**

In `frontend/src/api/client.ts` next to `apiPost`:

```ts
export async function apiPatch<T = unknown>(path: string, body?: unknown) {
  const r = await fetch(path, {
    method: "PATCH",
    headers: headers(),
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    const t = await r.text();
    throw new Error(messageFromHttpBody(t, r.statusText));
  }
  return (await r.json()) as T;
}
```

- [ ] **Step 2: Wire QuestionBankPage**

Import `apiPatch`, `Link` already present. Import:

```ts
import {
  catalogEmptyMessage,
  filterCanonicalByQuery,
  noMatchMessage,
  type CanonicalOpt,
} from "../utils/bankAssignKp";
```

Extend `BankItemDTO` with `question_knowledge_point_name?: string | null`.

State (near other sel-related state):

```ts
  const [kpCatalog, setKpCatalog] = useState<CanonicalOpt[] | null>(null);
  const [kpQuery, setKpQuery] = useState("");
  const [kpPicked, setKpPicked] = useState<string | null>(null);
  const [kpEditing, setKpEditing] = useState(false);
  const [kpBusy, setKpBusy] = useState(false);
  const [kpMsg, setKpMsg] = useState<string | null>(null);
```

When `sel?.id` changes, reset editing/query/picked/msg; if `sel.kind === "structured_question"`, load catalog:

```ts
void apiGet<{ items: CanonicalOpt[]; total: number }>("/api/knowledge-master", {
  subject: sel.subject_label || undefined,
  page: 1,
  page_size: 200,
}).then((r) => setKpCatalog(r.items || [])).catch(() => setKpCatalog([]));
```

Replace the structured-question «去工作台」段落 with:

- If `sel.kind === "structured_question"`:
  - Show current name: `sel.question_knowledge_point_name || sel.question_knowledge_point_keys?.[0]` when keys exist; button「更换」sets `kpEditing=true`.
  - If no keys, `kpEditing` defaults true (or treat missing keys as editing).
  - If `kpCatalog === []` (loaded empty): `{catalogEmptyMessage}` plus `<Link to="/">去工作台</Link>`. Do not show search. Do not show remix (already `remixAction==="none"`).
  - Else if editing: search input; list `filterCanonicalByQuery(kpCatalog||[], kpQuery)`; if filtered empty and query non-empty show `noMatchMessage`; click row sets `kpPicked`; button「保存」calls:

```ts
await apiPatch(`/api/question-bank/${sel.id}`, { knowledge_point_ids: [kpPicked] });
const d = await apiGet<BankItemDTO>(`/api/question-bank/${sel.id}`);
setSel(d);
setKpEditing(false);
```

Errors: `setKpMsg(e.message)` — `messageFromHttpBody` already strips `detail`.

Remix block stays gated by `remixAction !== "none"` which becomes `"similar"` after keys exist.

Do not add assign UI for explainer/practice/answers. Keep explainer empty-N copy as today.

- [ ] **Step 3: Manual check**

Refresh 题库详情：无考点题目出现搜索或空表说明，不再只丢「去工作台」而不给搜。有考点时先显示名字，点更换再搜。

- [ ] **Step 4: Commit**

```bash
git add frontend/src/api/client.ts frontend/src/pages/QuestionBankPage.tsx
git commit -m "feat: assign one canonical knowledge point on bank detail."
```

---

## Spec coverage

| Spec | Task |
|---|---|
| 结构化题补/换一个标准考点 | 5 |
| 保存写 link + `knowledge_point_keys_json` | 1 |
| 无效 id 人话 400 | 1, 3 |
| 详情显示人话名字 | 2 |
| 空表去工作台、不保存 | 4, 5 |
| 关键字无匹配 | 4, 5 |
| 保存后可复刻 | 1 + 现有 `remixActionForItem` |
| 说明/练习/答案无入口 | 5 |
| 不新建标准考点 | 全任务 |

## Self-review

- No TBD. PATCH 空列表会清空考点（UI 不发空列表）。
- `question_knowledge_point_name` 与 Task 2/5 一致。
- 文案与规格表一致。
