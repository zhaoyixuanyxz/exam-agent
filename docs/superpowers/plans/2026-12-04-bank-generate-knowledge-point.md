# 题库详情生成或自填一个考点 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 可用区结构化题详情能当场生成或自填一个考点并立刻挂上，不必去工作台；保存后可复刻相似题。

**Architecture:** 新服务 `upsert` 标准考点（同学科、名字去空白后相同则复用）。`POST /api/question-bank/{item_id}/knowledge-point` 要么自填 `name`，要么 `generate: true` 只看本题题干/选项调现有 DeepSeek 出名字。挂题复用 `apply_question_patch`（写 link + `knowledge_point_keys_json`）。前端生成/自填/再生成；空表不再只链工作台。

**Tech Stack:** Python 3.11、FastAPI、SQLAlchemy、pytest、React 18、TypeScript、node:test、DeepSeek（测试注入假生成函数）。

**Spec:** `docs/superpowers/specs/2026-12-04-bank-generate-knowledge-point-design.md`

---

## File map

- Create: `backend/app/services/bank_kp_assign.py` — 并表 + 生成名字 + 挂题
- Create: `backend/tests/test_bank_kp_assign.py`
- Modify: `backend/app/services/question_patch.py` — 链接 `raw_key` 可传
- Modify: `backend/app/models/schemas.py` — `BankKnowledgePointBody`
- Modify: `backend/app/api/question_bank_v23.py` — POST
- Modify: `backend/tests/test_question_bank_gate.py` — HTTP
- Modify: `frontend/src/utils/bankAssignKp.ts` — 空表/自填文案
- Modify: `frontend/src/utils/bankAssignKp.test.ts`
- Modify: `frontend/src/pages/QuestionBankPage.tsx`
- Do not：改工作台考点分析；remix job；说明/练习入口；一题多个考点。

---

### Task 1: 同学科同名并进标准表

**Files:**
- Create: `backend/tests/test_bank_kp_assign.py`
- Create: `backend/app/services/bank_kp_assign.py`

- [ ] **Step 1: Write the failing tests**

```python
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import KnowledgePointCanonical
from app.db.sync_session import sync_session
from app.main import app
from app.services.bank_kp_assign import upsert_canonical_by_name


def test_upsert_reuses_same_subject_and_name():
    with TestClient(app):
        with sync_session() as s:
            existing = KnowledgePointCanonical(
                id=str(uuid.uuid4()),
                standard_key="kp_sqrt",
                name="二次根式",
                subject="数学",
            )
            s.add(existing)
            s.commit()
            a = upsert_canonical_by_name(s, name="  二次根式  ", subject="数学")
            b = upsert_canonical_by_name(s, name="二次根式", subject="数学")
            s.flush()
            assert a.id == existing.id == b.id
            rows = s.scalars(
                select(KnowledgePointCanonical).where(KnowledgePointCanonical.subject == "数学")
            ).all()
            named = [r for r in rows if (r.name or "").strip() == "二次根式"]
            assert len(named) == 1


def test_upsert_blank_raises():
    with TestClient(app):
        with sync_session() as s:
            try:
                upsert_canonical_by_name(s, name="   ", subject="数学")
                raised = False
            except ValueError as e:
                raised = True
                assert "请写下考点名字" in str(e)
            assert raised is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_bank_kp_assign.py -q --tb=short`  
Cwd: `backend/`  
Expected: FAIL（模块不存在）

- [ ] **Step 3: Write minimal implementation**

`backend/app/services/bank_kp_assign.py`:

```python
from __future__ import annotations

import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import KnowledgePointCanonical


def normalize_kp_name(name: str) -> str:
    return " ".join((name or "").split()).casefold()


def upsert_canonical_by_name(
    session: Session, *, name: str, subject: str | None
) -> KnowledgePointCanonical:
    n = " ".join((name or "").split())
    if not n:
        raise ValueError("请写下考点名字")
    subj = (subject or "").strip() or None
    stmt = select(KnowledgePointCanonical)
    if subj:
        stmt = stmt.where(KnowledgePointCanonical.subject == subj)
    else:
        stmt = stmt.where(
            or_(
                KnowledgePointCanonical.subject.is_(None),
                KnowledgePointCanonical.subject == "",
            )
        )
    for row in session.scalars(stmt):
        if normalize_kp_name(row.name or "") == normalize_kp_name(n):
            return row
    kpc = KnowledgePointCanonical(
        id=str(uuid.uuid4()),
        standard_key=f"kp_{uuid.uuid4().hex[:12]}",
        name=n,
        aliases_json=[],
        subject=subj,
    )
    session.add(kpc)
    session.flush()
    return kpc
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_bank_kp_assign.py -q`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/tests/test_bank_kp_assign.py backend/app/services/bank_kp_assign.py
git commit -m "feat: upsert canonical knowledge points by subject and name."
```

---

### Task 2: 自填名字后挂到题目上

**Files:**
- Modify: `backend/app/services/question_patch.py`
- Modify: `backend/app/services/bank_kp_assign.py`
- Modify: `backend/tests/test_bank_kp_assign.py`

- [ ] **Step 1: Write the failing test**

Append to `backend/tests/test_bank_kp_assign.py`（`TestClient` 建会话 + `ExamPaper`，与 `test_question_patch_kp.py` 相同）：

```python
from app.db.models import ExamPaper, QuestionAsset, QuestionKnowledgeLink
from app.services.bank_kp_assign import assign_named_knowledge_point


def test_assign_named_writes_keys_and_manual_link():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            paper = ExamPaper(conversation_id=cid, source_type="test")
            s.add(paper)
            s.flush()
            qa = QuestionAsset(
                conversation_id=cid,
                paper_id=paper.id,
                structured_version=1,
                question_order=1,
                stem="题",
                knowledge_point_keys_json=["old"],
            )
            s.add(qa)
            s.commit()
            kpc = assign_named_knowledge_point(
                s,
                qa=qa,
                name="有理数",
                subject="数学",
                actor_user_id="u1",
                link_raw_key="manual",
            )
            s.commit()
            s.refresh(qa)
            assert qa.knowledge_point_keys_json == [kpc.standard_key]
            link = s.scalar(
                select(QuestionKnowledgeLink).where(
                    QuestionKnowledgeLink.question_asset_id == qa.id
                )
            )
            assert link is not None
            assert link.knowledge_point_id == kpc.id
            assert link.raw_key == "manual"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_bank_kp_assign.py::test_assign_named_writes_keys_and_manual_link -q --tb=short`  
Cwd: `backend/`  
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

In `apply_question_patch`, change the signature to:

```python
def apply_question_patch(
    session: Session,
    *,
    qa: QuestionAsset,
    body: QuestionAssetPatchRequest,
    actor_user_id: str,
    link_raw_key: str = "manual",
) -> None:
```

Use `raw_key=link_raw_key` when constructing `QuestionKnowledgeLink`.

In `bank_kp_assign.py`:

```python
from app.models.schemas import QuestionAssetPatchRequest
from app.db.models import QuestionAsset
from app.services.question_patch import apply_question_patch


def assign_named_knowledge_point(
    session: Session,
    *,
    qa: QuestionAsset,
    name: str,
    subject: str | None,
    actor_user_id: str,
    link_raw_key: str = "manual",
) -> KnowledgePointCanonical:
    kpc = upsert_canonical_by_name(session, name=name, subject=subject)
    apply_question_patch(
        session,
        qa=qa,
        body=QuestionAssetPatchRequest(knowledge_point_ids=[kpc.id]),
        actor_user_id=actor_user_id,
        link_raw_key=link_raw_key,
    )
    return kpc
```

Keep existing `review_status` `ValueError`. Existing PATCH callers omit `link_raw_key`（仍为 `manual`）。

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_bank_kp_assign.py tests/test_question_patch_kp.py -q`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/question_patch.py backend/app/services/bank_kp_assign.py backend/tests/test_bank_kp_assign.py
git commit -m "feat: attach a named canonical knowledge point onto a question."
```

---

### Task 3: 从模型文本解析考点名；生成可注入

**Files:**
- Modify: `backend/app/services/bank_kp_assign.py`
- Modify: `backend/tests/test_bank_kp_assign.py`

- [ ] **Step 1: Write the failing tests**

```python
from app.services.bank_kp_assign import parse_generated_kp_name, assign_generated_knowledge_point


def test_parse_generated_kp_name_from_json():
    assert parse_generated_kp_name('{"name":"二次根式"}') == "二次根式"


def test_parse_generated_empty_raises():
    try:
        parse_generated_kp_name('{"name":"  "}')
        raised = False
    except ValueError as e:
        raised = True
        assert "没能识别考点" in str(e)
    assert raised is True


def test_assign_generated_uses_injected_fn():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            paper = ExamPaper(conversation_id=cid, source_type="test")
            s.add(paper)
            s.flush()
            qa = QuestionAsset(
                conversation_id=cid,
                paper_id=paper.id,
                structured_version=1,
                question_order=1,
                stem="计算根式",
                options_json=["1", "2"],
                knowledge_point_keys_json=[],
            )
            s.add(qa)
            s.commit()
            kpc = assign_generated_knowledge_point(
                s,
                qa=qa,
                subject="数学",
                actor_user_id="u1",
                generate_name=lambda **_: "二次根式",
            )
            s.commit()
            s.refresh(qa)
            assert qa.knowledge_point_keys_json == [kpc.standard_key]
            link = s.scalar(
                select(QuestionKnowledgeLink).where(
                    QuestionKnowledgeLink.question_asset_id == qa.id
                )
            )
            assert link is not None
            assert link.raw_key == "generated"
            assert kpc.name == "二次根式"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_bank_kp_assign.py::test_parse_generated_kp_name_from_json tests/test_bank_kp_assign.py::test_parse_generated_empty_raises tests/test_bank_kp_assign.py::test_assign_generated_uses_injected_fn -q --tb=short`  
Cwd: `backend/`  
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
from pydantic import BaseModel

from app.services.json_from_llm import parse_pydantic_from_llm_text
from app.services.paper_ai import _invoke_text
from app.services.llm_errors import user_message_for_llm_error


class _KpNameOut(BaseModel):
    name: str = ""


def parse_generated_kp_name(text: str) -> str:
    try:
        obj = parse_pydantic_from_llm_text(text, _KpNameOut)
    except ValueError as e:
        raise ValueError("没能识别考点，请自填或再试") from e
    n = " ".join((obj.name or "").split())
    if not n:
        raise ValueError("没能识别考点，请自填或再试")
    return n


def default_generate_kp_name(*, stem: str, options: list | None, subject: str | None) -> str:
    opts = ""
    if options:
        opts = "\n选项：\n" + "\n".join(str(x) for x in options)
    system = (
        "你是中学教师。根据一道题判断最贴切的一个考点名称。"
        "只输出 JSON：{\"name\": \"考点名\"}。只要一个名字，不要编号。"
    )
    human = f"学科：{(subject or '').strip() or '未标'}\n题干：{(stem or '')[:4000]}{opts}"
    try:
        raw = _invoke_text(system, human, max_tokens=200, temperature=0.1)
    except Exception as e:
        raise ValueError(user_message_for_llm_error(e)) from e
    return parse_generated_kp_name(raw)


def assign_generated_knowledge_point(
    session: Session,
    *,
    qa: QuestionAsset,
    subject: str | None,
    actor_user_id: str,
    generate_name=None,
) -> KnowledgePointCanonical:
    fn = generate_name or (
        lambda **kw: default_generate_kp_name(
            stem=qa.stem or "",
            options=qa.options_json,
            subject=subject,
        )
    )
    name = fn(stem=qa.stem or "", options=qa.options_json, subject=subject)
    return assign_named_knowledge_point(
        session,
        qa=qa,
        name=name,
        subject=subject,
        actor_user_id=actor_user_id,
        link_raw_key="generated",
    )
```

Do not call the live API in tests.

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_bank_kp_assign.py -q`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/bank_kp_assign.py backend/tests/test_bank_kp_assign.py
git commit -m "feat: generate one knowledge point name for a bank question."
```

---

### Task 4: HTTP POST 生成或自填

**Files:**
- Modify: `backend/app/models/schemas.py`
- Modify: `backend/app/api/question_bank_v23.py`
- Modify: `backend/tests/test_question_bank_gate.py`

- [ ] **Step 1: Add schema + failing HTTP tests**

In `schemas.py` next to `QuestionAssetPatchRequest`:

```python
class BankKnowledgePointBody(BaseModel):
    generate: bool = False
    name: str | None = None
```

Append tests reusing `_confirmed_paper` + `approve_item` in `test_question_bank_gate.py`:

```python
def test_post_knowledge_point_name_empty_catalog():
    from app.services import bank_kp_assign as mod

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
        r = client.post(
            f"/api/question-bank/{iid}/knowledge-point",
            json={"name": "二次根式"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body.get("question_knowledge_point_name") == "二次根式"
        assert body.get("question_knowledge_point_keys")


def test_post_knowledge_point_generate_injected(monkeypatch):
    from app.services import bank_kp_assign as mod

    monkeypatch.setattr(
        mod,
        "default_generate_kp_name",
        lambda **_: "二次根式",
    )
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
        r = client.post(
            f"/api/question-bank/{iid}/knowledge-point",
            json={"generate": True},
        )
        assert r.status_code == 200
        assert r.json().get("question_knowledge_point_name") == "二次根式"


def test_post_knowledge_point_blank_name_400():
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
        r = client.post(
            f"/api/question-bank/{iid}/knowledge-point",
            json={"name": "  "},
        )
        assert r.status_code == 400
        assert "请写下考点名字" in r.text
```

If generate test fails because route still calls `assign_generated` without going through `default_generate_kp_name`, wire the route to call `default_generate_kp_name` inside `assign_generated_knowledge_point` (already the default).

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_question_bank_gate.py::test_post_knowledge_point_name_empty_catalog tests/test_question_bank_gate.py::test_post_knowledge_point_generate_injected tests/test_question_bank_gate.py::test_post_knowledge_point_blank_name_400 -q --tb=short`  
Cwd: `backend/`  
Expected: FAIL（404 路由不存在）

- [ ] **Step 3: Write the route**

Import `BankItemDTO`, `BankKnowledgePointBody`, `KIND_STRUCTURED`, `QuestionAsset`, `assign_named_knowledge_point`, `assign_generated_knowledge_point`, `bank_item_dto_for_approved_item`, `load_approved_bank_item`.

Register **before** `GET /question-bank/{asset_id}` is fine; path is more specific.

```python
@router.post("/question-bank/{item_id}/knowledge-point", response_model=BankItemDTO)
def post_question_knowledge_point(
    item_id: str,
    body: BankKnowledgePointBody,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> BankItemDTO:
    uid = (x_user_id or "").strip() or DEFAULT_USER_ID
    with sync_session() as s:
        user: AppUser = get_or_ensure_user(s, uid)
        item = load_approved_bank_item(s, user=user, item_id=item_id)
        if item is None or item.kind != KIND_STRUCTURED or not item.question_asset_id:
            raise HTTPException(404, "未在可用区")
        qa = s.get(QuestionAsset, item.question_asset_id)
        if qa is None:
            raise HTTPException(404, "未在可用区")
        if (user.role or "") not in ("admin", "researcher"):
            o = qa.owner_user_id
            if o and str(o) not in (str(user.id), str(DEFAULT_USER_ID)):
                raise HTTPException(403, "forbidden")
        dto = bank_item_dto_for_approved_item(s, user=user, item_id=item_id)
        subject = (dto.subject_label if dto else None) or None
        try:
            if body.generate:
                assign_generated_knowledge_point(
                    s, qa=qa, subject=subject, actor_user_id=uid
                )
            else:
                assign_named_knowledge_point(
                    s,
                    qa=qa,
                    name=body.name or "",
                    subject=subject,
                    actor_user_id=uid,
                    link_raw_key="manual",
                )
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        s.commit()
        out = bank_item_dto_for_approved_item(s, user=user, item_id=item_id)
        if out is None:
            raise HTTPException(404, "未在可用区")
        return out
```

If `generate` is false and name blank, `upsert` raises `请写下考点名字`.

If both `generate=true` and a name are sent, **generate wins**（本窗 UI 不会同时发）。

Need `QuestionAsset` import in the router file.

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_question_bank_gate.py::test_post_knowledge_point_name_empty_catalog tests/test_question_bank_gate.py::test_post_knowledge_point_generate_injected tests/test_question_bank_gate.py::test_post_knowledge_point_blank_name_400 tests/test_question_bank_gate.py::test_patch_unknown_kp_returns_chinese_400 -q`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/models/schemas.py backend/app/api/question_bank_v23.py backend/tests/test_question_bank_gate.py
git commit -m "feat: POST bank knowledge-point generate or typed name."
```

---

### Task 5: 前端文案：空表不再只赶工作台

**Files:**
- Modify: `frontend/src/utils/bankAssignKp.ts`
- Modify: `frontend/src/utils/bankAssignKp.test.ts`

- [ ] **Step 1: Update tests**

```ts
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  catalogEmptyMessage,
  fillBlankMessage,
  filterCanonicalByQuery,
  generateEmptyMessage,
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
  it("empty catalog copy has no workbench-only requirement", () => {
    assert.equal(catalogEmptyMessage.includes("工作台"), false);
    assert.match(catalogEmptyMessage, /生成|自填/);
  });
  it("no match copy", () => {
    assert.match(noMatchMessage, /没有叫这个名字/);
  });
  it("fill blank copy", () => {
    assert.equal(fillBlankMessage, "请写下考点名字");
  });
  it("generate empty copy", () => {
    assert.equal(generateEmptyMessage, "没能识别考点，请自填或再试");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `node --test src/utils/bankAssignKp.test.ts`  
Cwd: `frontend/`  
Expected: FAIL（旧文案含「工作台」）

- [ ] **Step 3: Write copy**

```ts
export type CanonicalOpt = { id: string; name: string; standard_key: string };

export const catalogEmptyMessage =
  "还没有现成考点可搜，可点生成或自己写一个名字。";

export const noMatchMessage = "没有叫这个名字的考点";

export const fillBlankMessage = "请写下考点名字";

export const generateEmptyMessage = "没能识别考点，请自填或再试";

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

- [ ] **Step 4: Run test**

Run: `node --test src/utils/bankAssignKp.test.ts`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/utils/bankAssignKp.ts frontend/src/utils/bankAssignKp.test.ts
git commit -m "feat: bank assign copy allows generate and typed names."
```

---

### Task 6: 详情页生成、自填、再生成

**Files:**
- Modify: `frontend/src/pages/QuestionBankPage.tsx`

- [ ] **Step 1: Wire actions**

Keep existing `apiPatch` 搜选保存。Add:

```ts
const [kpDraft, setKpDraft] = useState("");
```

Reset `kpDraft` when `sel?.id` changes.

Shared apply helper after POST/PATCH（已有 list merge）：

```ts
  const applyBankItem = (d: BankItemDTO) => {
    setSel(d);
    setData((prev) => {
      if (!prev) return prev;
      const idx = prev.items.findIndex((x) => x.id === d.id);
      if (idx < 0) return prev;
      const items = prev.items.slice();
      items[idx] = d;
      return { ...prev, items };
    });
  };

  const postKnowledgePoint = async (body: { generate?: boolean; name?: string }) => {
    if (!sel || kpBusy) return;
    setKpBusy(true);
    setKpMsg(null);
    try {
      const d = await apiPost<BankItemDTO>(
        `/api/question-bank/${sel.id}/knowledge-point`,
        body,
      );
      applyBankItem(d);
      setKpEditing(false);
      setKpPicked(null);
      setKpQuery("");
      setKpDraft("");
    } catch (e) {
      setKpMsg(e instanceof Error ? e.message : "保存失败");
    } finally {
      setKpBusy(false);
    }
  };
```

Refactor `saveKnowledgePoint` to use `applyBankItem` after GET.

Replace the `kpCatalog.length === 0` **only-workbench** branch: still show 生成 + 自填；表空不渲染搜索列表。`catalogEmptyMessage` 作提示，**不要** `Link` 去工作台。

有列表时：生成、再生成、自填与搜索并存。

按钮：

- 无考点或编辑中：`生成考点` → `postKnowledgePoint({ generate: true })`
- 已有考点查看态：`再生成` 同样 `generate: true`
- 自填：input `kpDraft` + `确定`；若 `!kpDraft.trim()` 则 `setKpMsg(fillBlankMessage)` 不发请求
- 搜选保存逻辑不变

Explainer 无考点列表仍可保留「去工作台」——那是整份说明，不在本 spec。

- [ ] **Step 2: Manual check**

刷新题库结构化题：空表也能生成或自填；成功后出现复刻相似题；再生成换名字；说明/练习无这些按钮。

- [ ] **Step 3: Commit**

```bash
git add frontend/src/pages/QuestionBankPage.tsx
git commit -m "feat: generate or type a knowledge point on bank detail."
```

---

## Spec coverage

| Spec | Task |
|---|---|
| 只给当前结构化题 | 4, 6 |
| 生成立刻挂上 | 3, 4, 6 |
| 再生成换掉 | 3, 6 |
| 自填进表、同名并 | 1, 2, 4 |
| 空表不强制工作台 | 5, 6 |
| 表非空仍可搜 + 生成 | 6 |
| 挂题写 keys | 2 |
| HTTP 400 人话 | 4 |
| 说明/练习无入口 | 6 |
| 不改工作台流水线 | 全任务 |

## Self-review

- No TBD. `generate` 与 `name` 同时出现时 generate 优先。
- `link_raw_key` 在 Task 2 加入 `apply_question_patch`，Task 3 生成用 `generated`。
- 测试注入走 `default_generate_kp_name` monkeypatch，与 Task 3 默认函数同名。
