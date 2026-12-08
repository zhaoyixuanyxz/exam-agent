# 复刻相似题无解析仍可出 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 已挂考点的结构化题，没有解析也能点「复刻相似题」；有可抽思路时仍锁考法。

**Architecture:** 同一 `POST /remix-similar`。`validate_similar` 不再因空解析 400。`run_similar` 用 `extract_approach_text` 分支 prompt 与快照 `approach_text`。`BankItemDTO.has_similar_approach` 给详情灰字。路径 2、3 不动。

**Tech Stack:** Python 3.11、FastAPI、SQLAlchemy、pytest、React 18、TypeScript、node:test。

**Spec:** `docs/superpowers/specs/2026-12-07-remix-similar-optional-approach-design.md`

---

## File map

- Modify: `backend/app/services/remix_run.py` — 去掉思路 400；分支 extra；快照空字符串
- Modify: `backend/tests/test_remix_run.py` — 空解析可跑；有思路仍锁
- Modify: `backend/app/models/schemas.py` — `has_similar_approach`
- Modify: `backend/app/services/question_bank_query.py` — 填布尔值
- Modify: `frontend/src/utils/remixUi.ts` — 灰字
- Modify: `frontend/src/utils/remixUi.test.ts`
- Modify: `frontend/src/pages/QuestionBankPage.tsx`
- Do not：改 `remix-explainer-paper` / `remix-practice`；新 POST 字段；两个按钮。

Cwd for pytest: `backend/`。Cwd for node tests: `frontend/`。

---

### Task 1: 空解析不再 400，prompt 不锁考法

**Files:**
- Modify: `backend/tests/test_remix_run.py`
- Modify: `backend/app/services/remix_run.py`

- [ ] **Step 1: Write the failing tests**

Replace `test_structured_missing_approach` and add a lock-regression next to it in `backend/tests/test_remix_run.py`:

```python
def test_structured_missing_approach_runs_without_method_lock():
    with TestClient(app) as client:
        _, _, item_id, _ = _approved_structured(client, explanation="")
        captured: dict = {}

        def fake_gen(*args, **kwargs):
            captured["extra"] = kwargs.get("extra_instructions") or ""
            return _questions(kwargs.get("n", 1), "新题")

        with patch("app.services.remix_run.generate_practice_set", side_effect=fake_gen), patch(
            "app.services.remix_persist.render_practice_pdf", side_effect=_fake_render
        ), patch("app.services.remix_persist.render_answer_pdf", side_effect=_fake_render):
            with sync_session() as s:
                user = _default_user(s)
                gen_id = run_similar(s, user, item_id, count=1)
                s.commit()
                g = s.scalar(select(GovernanceGroup).where(GovernanceGroup.generation_id == gen_id))
        extra = captured.get("extra") or ""
        assert "考法必须是" not in extra
        assert "禁止照抄原题" in extra
        assert "填空" in extra
        snap = g.config_snapshot_json or {}
        assert snap.get("remix_kind") == "similar_question"
        assert snap.get("approach_text") == ""
        assert g.status == "pending_review"


def test_similar_with_approach_locks_method():
    with TestClient(app) as client:
        _, _, item_id, _ = _approved_structured(
            client, explanation="【思路】先配方再开方\n【解答】1\n【相关知识点】二次根式"
        )
        captured: dict = {}

        def fake_gen(*args, **kwargs):
            captured["extra"] = kwargs.get("extra_instructions") or ""
            return _questions(kwargs.get("n", 1), "新题")

        with patch("app.services.remix_run.generate_practice_set", side_effect=fake_gen), patch(
            "app.services.remix_persist.render_practice_pdf", side_effect=_fake_render
        ), patch("app.services.remix_persist.render_answer_pdf", side_effect=_fake_render):
            with sync_session() as s:
                user = _default_user(s)
                gen_id = run_similar(s, user, item_id, count=1)
                s.commit()
                g = s.scalar(select(GovernanceGroup).where(GovernanceGroup.generation_id == gen_id))
        extra = captured.get("extra") or ""
        assert "考法必须是：先配方再开方" in extra
        snap = g.config_snapshot_json or {}
        assert snap.get("approach_text") == "先配方再开方"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_remix_run.py::test_structured_missing_approach_runs_without_method_lock tests/test_remix_run.py::test_similar_with_approach_locks_method -q --tb=short`  
Cwd: `backend/`  
Expected: FAIL（旧测试名还在，或空解析仍 400）

- [ ] **Step 3: Write minimal implementation**

In `backend/app/services/remix_run.py`:

1. Delete `_MSG_NEED_APPROACH`.
2. Add helper (near `_has_three_part_outline`):

```python
def similar_extra_instructions(*, approach: str | None, qtype_lock: str) -> str:
    no_copy = "禁止照抄原题，必须更换情景与数字。"
    type_line = f"题型必须保持为：{qtype_lock}。" if qtype_lock else ""
    if approach:
        return f"【复刻锁】考法必须是：{approach}。{no_copy}{type_line}"
    return f"【复刻锁】{no_copy}{type_line}"
```

3. In `validate_similar`, delete the `extract_approach_text` / `if not approach: raise RemixError` block. Keep keys check.

4. In `run_similar`, after extracting `approach`, do **not** raise. Build extra with:

```python
    approach = extract_approach_text(qa.explanation)
    canon = _canonical_qtype(qtype)
    extra = similar_extra_instructions(
        approach=approach,
        qtype_lock=(canon or qtype),
    )
```

Replace the old `extra = (f"【复刻锁】考法必须是：{approach}。...` block. Keep `generate_practice_set(..., extra_instructions=extra)`.

5. Snapshot:

```python
            "approach_text": approach or "",
```

Do not change `validate_explainer_paper` / `run_explainer_paper` / `run_practice`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_remix_run.py::test_structured_missing_approach_runs_without_method_lock tests/test_remix_run.py::test_similar_with_approach_locks_method tests/test_remix_run.py::test_similar_success_creates_pending_group tests/test_remix_run.py::test_kind_mismatch_raises_remix_error -q --tb=short`  
Cwd: `backend/`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/tests/test_remix_run.py backend/app/services/remix_run.py
git commit -m "feat: remix similar without an explanation."
```

---

### Task 2: 详情布尔值 has_similar_approach

**Files:**
- Modify: `backend/tests/test_remix_run.py`
- Modify: `backend/app/models/schemas.py`
- Modify: `backend/app/services/question_bank_query.py`

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_remix_run.py`:

```python
def test_bank_item_has_similar_approach_flag():
    with TestClient(app) as client:
        _, _, with_id, _ = _approved_structured(
            client, explanation="【思路】先画图\n【解答】1\n【相关知识点】勾股"
        )
        _, _, empty_id, _ = _approved_structured(client, explanation="")
        got = client.get(f"/api/question-bank/{with_id}")
        empty = client.get(f"/api/question-bank/{empty_id}")
        assert got.status_code == 200
        assert got.json().get("has_similar_approach") is True
        assert empty.status_code == 200
        assert empty.json().get("has_similar_approach") is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_remix_run.py::test_bank_item_has_similar_approach_flag -q --tb=short`  
Cwd: `backend/`  
Expected: FAIL（字段缺失，值为 `None`）

- [ ] **Step 3: Write minimal implementation**

`backend/app/models/schemas.py` `BankItemDTO` 在 `question_knowledge_point_name` 后加：

```python
    has_similar_approach: bool = False
```

`backend/app/services/question_bank_query.py`:

Import:

```python
from app.services.remix_text import extract_approach_text
```

In `_bank_item_dto`, before `return BankItemDTO(`:

```python
    has_approach = bool(qa is not None and extract_approach_text(qa.explanation))
```

Pass `has_similar_approach=has_approach` into `BankItemDTO(...)`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_remix_run.py::test_bank_item_has_similar_approach_flag tests/test_question_bank_gate.py::test_bank_detail_exposes_question_knowledge_point_name -q --tb=short`  
Cwd: `backend/`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/tests/test_remix_run.py backend/app/models/schemas.py backend/app/services/question_bank_query.py
git commit -m "feat: expose whether a bank item has remix approach text."
```

---

### Task 3: 按钮下灰字

**Files:**
- Modify: `frontend/src/utils/remixUi.ts`
- Modify: `frontend/src/utils/remixUi.test.ts`
- Modify: `frontend/src/pages/QuestionBankPage.tsx`

- [ ] **Step 1: Write the failing tests**

Add to `frontend/src/utils/remixUi.test.ts`:

```typescript
import { remixActionForItem, similarApproachHint } from "./remixUi.ts";

describe("similarApproachHint", () => {
  it("locks vs autonomous copy", () => {
    assert.equal(similarApproachHint(true), "将按解析里的思路复刻");
    assert.equal(similarApproachHint(false), "本题没有解析，将按考点出相似题");
  });
});
```

Keep existing `remixActionForItem` import/tests; merge the import line instead of duplicating.

- [ ] **Step 2: Run test to verify it fails**

Run: `node --test src/utils/remixUi.test.ts`  
Cwd: `frontend/`  
Expected: FAIL（`similarApproachHint` 未导出）

- [ ] **Step 3: Write minimal implementation**

`frontend/src/utils/remixUi.ts` 末尾：

```typescript
export function similarApproachHint(hasApproach: boolean): string {
  return hasApproach ? "将按解析里的思路复刻" : "本题没有解析，将按考点出相似题";
}
```

`frontend/src/pages/QuestionBankPage.tsx`:

1. Change import to `import { remixActionForItem, similarApproachHint } from "../utils/remixUi";`
2. On `BankItemDTO` add `has_similar_approach?: boolean;`
3. Replace the `remixAction === "similar"` block with:

```tsx
                  {remixAction === "similar" && (
                    <div className="space-y-1">
                      <label className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
                        数量（1–10）
                        <input
                          type="number"
                          min={1}
                          max={10}
                          className="w-16 rounded-lg border border-slate-200 bg-white px-2 py-1 text-sm text-slate-800"
                          value={similarCount}
                          disabled={remixBusy}
                          onChange={(e) => {
                            const n = Number.parseInt(e.target.value, 10);
                            if (!Number.isNaN(n)) setSimilarCount(Math.min(10, Math.max(1, n)));
                          }}
                        />
                        <button
                          type="button"
                          disabled={remixBusy}
                          className="rounded-lg bg-violet-700 px-3 py-1.5 text-sm font-medium text-white shadow-sm hover:opacity-95 disabled:opacity-50"
                          onClick={() =>
                            void startRemix(() =>
                              apiPost<RemixJobDTO>(`/api/question-bank/${sel.id}/remix-similar`, {
                                count: similarCount,
                              }),
                            )
                          }
                        >
                          复刻相似题
                        </button>
                      </label>
                      <p className="text-xs text-slate-500">
                        {similarApproachHint(Boolean(sel.has_similar_approach))}
                      </p>
                    </div>
                  )}
```

POST body stays `{ count }`. Do not add a second button.

- [ ] **Step 4: Run tests to verify they pass**

Run: `node --test src/utils/remixUi.test.ts`  
Cwd: `frontend/`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/utils/remixUi.ts frontend/src/utils/remixUi.test.ts frontend/src/pages/QuestionBankPage.tsx
git commit -m "feat: show remix similar approach hint on bank detail."
```

---

### Task 4: 缺考点与路径 2/3 回归

**Files:**
- Test: `backend/tests/test_remix_run.py`（已有用例，本任务只跑）

- [ ] **Step 1: Confirm missing-keys still 400**

If `test_remix_run.py` already has a missing-keys similar test, keep it. If not, add:

```python
def test_similar_missing_keys_still_400():
    with TestClient(app) as client:
        _, _, item_id, _ = _approved_structured(client, kp_keys=[])
        with sync_session() as s:
            user = _default_user(s)
            with pytest.raises(RemixError) as exc:
                run_similar(s, user, item_id, count=1)
            assert exc.value.message == "请先补考点再复刻"
            assert exc.value.status_code == 400
```

- [ ] **Step 2: Run the regression set**

Run: `python -m pytest tests/test_remix_run.py tests/test_remix_api.py -q --tb=short`  
Cwd: `backend/`  
Expected: PASS。不得出现文案「请先把解析补成思路、解答、相关知识点」。路径 2/3 用例（`test_explainer_*`、`test_practice_*` 若存在）仍过。

- [ ] **Step 3: Commit only if Step 1 added a test**

```bash
git add backend/tests/test_remix_run.py
git commit -m "test: remix similar still requires a knowledge point."
```

If no file change, skip commit.

---

## Self-review vs spec

| Spec | Task |
|---|---|
| 一个按钮、同一 POST、`{count}` | 1, 3 |
| 抽得出思路锁考法 | 1 `test_similar_with_approach_locks_method` |
| 抽不出自主、不 400、快照 `approach_text==""` | 1 |
| `has_similar_approach` | 2 |
| 灰字两句 | 3 |
| 缺考点仍 400 | 4 |
| 不改路径 2、3 | 1 明确不改；4 回归 |
| 不做两个按钮 / mode 字段 | 全程 |

无 TBD。字段名全程 `has_similar_approach`、`similarApproachHint`、`similar_extra_instructions`。
