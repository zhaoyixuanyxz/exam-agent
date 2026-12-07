# 复刻结果留在题库详情 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 题库三种复刻成功后不进治理；题干和下载挂在来源详情「去治理」下面，只留最新一份。

**Architecture:** `persist_practice_set` 只写 PDF 并用 `artifact_download_url` 给出下载路径，不再 `record_chat_generation`。`run_*` 返回结果字典。`remix_jobs.result_json` 存成功结果。详情 `latest_remix` 取该来源最新 `succeeded` 任务。前端成功后刷新详情，不跳治理。

**Tech Stack:** Python 3.11、FastAPI、SQLAlchemy、pytest、React 18、TypeScript、node:test。

**Spec:** `docs/superpowers/specs/2026-12-07-bank-remix-stay-on-item-design.md`

---

## File map

- Modify: `backend/app/services/remix_persist.py` — 不建组；返回题目 + 下载 URL
- Modify: `backend/app/services/remix_run.py` — `run_*` 返回该结果，不再返回 generation_id
- Modify: `backend/app/db/models.py` + `backend/app/db/migrate.py` — `remix_jobs.result_json`
- Modify: `backend/app/services/remix_jobs.py` — `mark_succeeded(..., result=)`
- Modify: `backend/app/api/question_bank_v23.py` — worker 不再查 GovernanceGroup
- Modify: `backend/app/models/schemas.py` — `BankItemDTO.latest_remix`；`RemixJobDTO.governance_group_id` 可空
- Modify: `backend/app/services/question_bank_query.py` — 填 `latest_remix`
- Modify: `backend/tests/test_remix_run.py`、`test_remix_api.py`、`test_remix_jobs.py`
- Modify: `frontend/src/pages/QuestionBankPage.tsx`
- Do not：新业务表；治理列表加筛选；批量删旧复刻组；改工作台 `commit_practice_artifacts` 默认路径。

Cwd pytest: `backend/`。Cwd node: `frontend/`。

---

### Task 1: persist 只写 PDF，不建待审组

**Files:**
- Modify: `backend/app/services/remix_persist.py`
- Modify: `backend/app/services/remix_run.py`
- Modify: `backend/tests/test_remix_run.py`

- [ ] **Step 1: Write the failing test**

In `backend/tests/test_remix_run.py` add (keep `_approved_structured` / `_fake_render` / `_questions`):

```python
def test_similar_success_does_not_create_governance_group():
    with TestClient(app) as client:
        cid, _, item_id, _ = _approved_structured(client)
        n_before = None
        with sync_session() as s:
            n_before = s.scalar(select(func.count()).select_from(GovernanceGroup))

        def fake_gen(*args, **kwargs):
            return _questions(kwargs.get("n", 3), "新题")

        with patch("app.services.remix_run.generate_practice_set", side_effect=fake_gen), patch(
            "app.services.remix_persist.render_practice_pdf", side_effect=_fake_render
        ), patch("app.services.remix_persist.render_answer_pdf", side_effect=_fake_render):
            with sync_session() as s:
                user = _default_user(s)
                out = run_similar(s, user, item_id, count=3)
                s.commit()
        assert isinstance(out, dict)
        assert len(out.get("questions") or []) == 3
        assert (out.get("questions") or [])[0].get("stem")
        assert (out.get("practice_download_url") or "").startswith("/export-files/")
        assert (out.get("answer_download_url") or "").startswith("/export-files/")
        assert out.get("remix_kind") == "similar_question"
        with sync_session() as s:
            n_after = s.scalar(select(func.count()).select_from(GovernanceGroup))
        assert n_after == n_before
        bank = client.get("/api/question-bank", params={"conversation_id": cid})
        assert bank.json()["total"] == 1
```

Then **change** existing tests that do `GovernanceGroup.generation_id == gen_id` after `run_similar` / `run_explainer_paper` / `run_practice` (including `test_structured_missing_approach_runs_without_method_lock`, `test_similar_with_approach_locks_method`, `test_similar_success_creates_pending_group`): they must not require a pending group. Keep extra_instructions asserts. Remove snapshot-on-group asserts. Rename or replace `test_similar_success_creates_pending_group` so it does not expect a pending group (the new test above covers success + bank total).

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_remix_run.py::test_similar_success_does_not_create_governance_group -q --tb=short`  
Cwd: `backend/`  
Expected: FAIL（`run_similar` 仍返回 generation_id 字符串，且会建组）

- [ ] **Step 3: Write minimal implementation**

`backend/app/services/remix_persist.py` — change `persist_practice_set` to **not** call `commit_practice_artifacts`. After rendering PDFs:

```python
from app.services.artifact_url import artifact_download_url

def persist_practice_set(...) -> dict:
    # ... mkdir, render both PDFs as today ...
    questions = [
        {
            "qtype": q.qtype,
            "stem": q.stem,
            "options": list(q.options or []),
            "answer_outline": q.answer_outline,
        }
        for q in practice.questions
    ]
    return {
        "remix_kind": str((snapshot or {}).get("remix_kind") or ""),
        "questions": questions,
        "practice_download_url": artifact_download_url(q_path.as_posix()),
        "answer_download_url": artifact_download_url(a_path.as_posix()),
    }
```

Remove unused `commit_practice_artifacts` import if nothing else in the file uses it. Do **not** change `app.agent.tools.commit_practice_artifacts` (workbench still uses it).

`run_similar` / `run_explainer_paper` / `run_practice`: `return persist_practice_set(...)` now returns the dict. Delete any logic that treated the return as `generation_id`.

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_remix_run.py -q --tb=short`  
Cwd: `backend/`  
Expected: PASS。若其它用例仍按 generation_id 查组，按 Step 1 改到绿。

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/remix_persist.py backend/app/services/remix_run.py backend/tests/test_remix_run.py
git commit -m "feat: persist bank remix PDFs without a governance group."
```

---

### Task 2: 成功任务写入 result_json；worker 不再找组

**Files:**
- Modify: `backend/app/db/models.py`
- Modify: `backend/app/db/migrate.py`
- Modify: `backend/app/services/remix_jobs.py`
- Modify: `backend/app/api/question_bank_v23.py`
- Modify: `backend/tests/test_remix_jobs.py`
- Modify: `backend/tests/test_remix_api.py`

- [ ] **Step 1: Write the failing tests**

`backend/tests/test_remix_jobs.py` — update success case:

```python
def test_mark_succeeded_stores_result_json():
    with TestClient(app):
        with sync_session() as s:
            j = create_running_job(s, source_item_id="it1", remix_kind="similar_question")
            s.commit()
            jid = j.id
        payload = {
            "remix_kind": "similar_question",
            "questions": [{"qtype": "填空", "stem": "一", "options": [], "answer_outline": "【思路】a\n【解答】b\n【相关知识点】c"}],
            "practice_download_url": "/export-files/a.pdf",
            "answer_download_url": "/export-files/b.pdf",
        }
        with sync_session() as s:
            assert mark_succeeded(s, jid, result=payload) is True
            s.commit()
        with sync_session() as s:
            got = s.get(RemixJob, jid)
            assert got.status == "succeeded"
            assert got.governance_group_id is None
            assert got.result_json["questions"][0]["stem"] == "一"
```

Change existing `mark_succeeded(s, j.id, governance_group_id="g1")` callers in this file to `result={...}` (minimal dict). Late-success test: `mark_succeeded(..., result={}) is False`.

`backend/tests/test_remix_api.py` `test_get_remix_job_shape`: after poll succeeded,

```python
        assert data["status"] == "succeeded"
        assert data.get("governance_group_id") in (None, "")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_remix_jobs.py tests/test_remix_api.py::test_get_remix_job_shape -q --tb=short`  
Cwd: `backend/`  
Expected: FAIL（无 `result_json` / `mark_succeeded` 仍要 group id / API 成功仍有 group）

- [ ] **Step 3: Write minimal implementation**

`RemixJob` add: `result_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)`

`apply_sqlite_remix_jobs`: after CREATE TABLE, if column missing:

```python
    cols = {row[1] for row in connection.execute(text("PRAGMA table_info(remix_jobs)"))}
    if "result_json" not in cols:
        connection.execute(text("ALTER TABLE remix_jobs ADD COLUMN result_json TEXT"))
```

(Follow the same PRAGMA pattern used for other tables in `migrate.py`.)

```python
def mark_succeeded(session: Session, job_id: str, *, result: dict) -> bool:
    row = session.get(RemixJob, job_id)
    if row is None or row.status != "running":
        return False
    row.status = "succeeded"
    row.result_json = dict(result)
    row.governance_group_id = None
    row.message = None
    row.updated_at = datetime.utcnow()
    return True
```

`_execute_remix` in `question_bank_v23.py`: replace the block that loads `GovernanceGroup` by `generation_id` with:

```python
            out = ...  # return value of run_*
            if not isinstance(out, dict) or not out.get("questions"):
                mark_failed(s, job_id, _MSG_GEN_FAILED)
            elif not mark_succeeded(s, job_id, result=out):
                s.rollback()
                return
```

Assign `out = run_similar(...)` (and the other two) instead of `gen_id =`.

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_remix_jobs.py tests/test_remix_api.py tests/test_remix_run.py -q --tb=short`  
Cwd: `backend/`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/db/models.py backend/app/db/migrate.py backend/app/services/remix_jobs.py backend/app/api/question_bank_v23.py backend/tests/test_remix_jobs.py backend/tests/test_remix_api.py
git commit -m "feat: store remix success on the job instead of a governance group."
```

---

### Task 3: 详情 latest_remix

**Files:**
- Modify: `backend/app/models/schemas.py`
- Modify: `backend/app/services/question_bank_query.py`
- Modify: `backend/tests/test_remix_run.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_bank_detail_latest_remix_is_newest_success():
    with TestClient(app) as client:
        _, _, item_id, _ = _approved_structured(client)

        def fake_gen(n=1, stem="A", **kwargs):
            return _questions(kwargs.get("n", n), stem)

        def run_once(prefix: str, n: int):
            def fg(*args, **kwargs):
                return fake_gen(n=kwargs.get("n", n), stem=prefix)
            with patch("app.services.remix_run.generate_practice_set", side_effect=fg), patch(
                "app.services.remix_persist.render_practice_pdf", side_effect=_fake_render
            ), patch("app.services.remix_persist.render_answer_pdf", side_effect=_fake_render):
                posted = client.post(
                    f"/api/question-bank/{item_id}/remix-similar",
                    json={"count": n},
                )
                assert posted.status_code == 200
                jid = posted.json()["job_id"]
                polled = client.get(f"/api/question-bank/remix-jobs/{jid}")
                assert polled.json()["status"] == "succeeded"

        run_once("第一", 1)
        det1 = client.get(f"/api/question-bank/{item_id}").json()
        assert det1.get("latest_remix")
        assert len(det1["latest_remix"]["questions"]) == 1
        assert "第一" in det1["latest_remix"]["questions"][0]["stem"]

        run_once("第二", 2)
        det2 = client.get(f"/api/question-bank/{item_id}").json()
        stems = [q["stem"] for q in det2["latest_remix"]["questions"]]
        assert len(stems) == 2
        assert all("第二" in s for s in stems)
        assert all("第一" not in s for s in stems)
        assert det2["latest_remix"]["practice_download_url"]
        assert det2["latest_remix"]["answer_download_url"]
```

If background jobs in TestClient are synchronous enough (existing `test_get_remix_job_shape` already polls succeeded), this pattern is OK.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_remix_run.py::test_bank_detail_latest_remix_is_newest_success -q --tb=short`  
Cwd: `backend/`  
Expected: FAIL（无 `latest_remix`）

- [ ] **Step 3: Write minimal implementation**

`schemas.py`:

```python
class BankRemixQuestionDTO(BaseModel):
    qtype: str = ""
    stem: str = ""
    options: list = Field(default_factory=list)
    answer_outline: str = ""


class BankLatestRemixDTO(BaseModel):
    job_id: str
    remix_kind: str = ""
    questions: list[BankRemixQuestionDTO] = Field(default_factory=list)
    practice_download_url: str = ""
    answer_download_url: str = ""
```

On `BankItemDTO`: `latest_remix: BankLatestRemixDTO | None = None`

`question_bank_query.py`: import `RemixJob`, `BankLatestRemixDTO`. Helper:

```python
def _latest_remix_for_item(session: Session, item_id: str) -> BankLatestRemixDTO | None:
    row = session.scalar(
        select(RemixJob)
        .where(RemixJob.source_item_id == item_id, RemixJob.status == "succeeded")
        .order_by(RemixJob.updated_at.desc())
    )
    if row is None or not isinstance(row.result_json, dict):
        return None
    data = dict(row.result_json)
    data["job_id"] = row.id
    data["remix_kind"] = data.get("remix_kind") or row.remix_kind
    return BankLatestRemixDTO.model_validate(data)
```

Pass `latest_remix=_latest_remix_for_item(session, item.id)` into `BankItemDTO(...)`.

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_remix_run.py::test_bank_detail_latest_remix_is_newest_success tests/test_question_bank_gate.py::test_bank_detail_exposes_question_knowledge_point_name -q --tb=short`  
Cwd: `backend/`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/models/schemas.py backend/app/services/question_bank_query.py backend/tests/test_remix_run.py
git commit -m "feat: expose latest remix preview on bank item detail."
```

---

### Task 4: 页面挂在「去治理」下，成功不跳治理

**Files:**
- Modify: `frontend/src/pages/QuestionBankPage.tsx`

- [ ] **Step 1: Write the failing check**

There is no page runner. Add a tiny helper test file `frontend/src/utils/remixResultCopy.test.ts`:

```typescript
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { REMIX_TIMEOUT_MSG } from "./remixResultCopy.ts";

describe("remix timeout copy", () => {
  it("does not send teachers to governance", () => {
    assert.equal(REMIX_TIMEOUT_MSG, "复刻超时，请稍后重试");
    assert.equal(REMIX_TIMEOUT_MSG.includes("治理"), false);
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `node --test src/utils/remixResultCopy.test.ts`  
Cwd: `frontend/`  
Expected: FAIL（模块不存在）

- [ ] **Step 3: Write minimal implementation**

Create `frontend/src/utils/remixResultCopy.ts`:

```typescript
export const REMIX_TIMEOUT_MSG = "复刻超时，请稍后重试";
```

`QuestionBankPage.tsx`:

1. Import `REMIX_TIMEOUT_MSG`. Use it in `pollRemixJob` instead of `复刻超时，请稍后在治理页查看`.
2. On `BankItemDTO` add:

```typescript
  latest_remix?: {
    job_id: string;
    remix_kind: string;
    questions: { qtype: string; stem: string; options?: string[]; answer_outline?: string }[];
    practice_download_url: string;
    answer_download_url: string;
  } | null;
```

3. `startRemix`: on success, `await` existing detail loader for `sel.id` (the function that `apiGet`s `/api/question-bank/${id}`). **Do not** `navigate` to `/governance`. On failed, only `setRemixMsg`.
4. After the「去治理」`<p>`, if `sel.latest_remix`：

```tsx
              {sel.latest_remix && (
                <div className="space-y-2 rounded-xl border border-slate-200 bg-white p-3">
                  <p className="text-sm font-medium text-slate-800">本次复刻</p>
                  <ol className="list-decimal space-y-2 pl-5 text-sm text-slate-800">
                    {sel.latest_remix.questions.map((q, i) => (
                      <li key={`${sel.latest_remix!.job_id}-${i}`}>
                        <MathText text={q.stem} />
                        {/* options if any; answers in <details> */}
                        <details className="mt-1 text-xs text-slate-600">
                          <summary>答案</summary>
                          <MathText text={q.answer_outline || ""} />
                        </details>
                      </li>
                    ))}
                  </ol>
                  <p className="flex flex-wrap gap-3 text-sm">
                    <a className="text-violet-600 underline" href={sel.latest_remix.practice_download_url}>
                      下载练习
                    </a>
                    <a className="text-violet-600 underline" href={sel.latest_remix.answer_download_url}>
                      下载答案
                    </a>
                  </p>
                  <button
                    type="button"
                    disabled={remixBusy}
                    className="rounded-lg border border-violet-300 bg-white px-3 py-1.5 text-sm text-violet-800"
                    onClick={() => {
                      if (remixAction === "similar") {
                        void startRemix(() =>
                          apiPost<RemixJobDTO>(`/api/question-bank/${sel.id}/remix-similar`, {
                            count: similarCount,
                          }),
                        );
                      } else if (remixAction === "explainer") {
                        void startRemix(() =>
                          apiPost<RemixJobDTO>(`/api/question-bank/${sel.id}/remix-explainer-paper`, {
                            difficulty: remixDifficulty,
                            include_figures: includeFigures,
                          }),
                        );
                      } else if (remixAction === "practice") {
                        void startRemix(() =>
                          apiPost<RemixJobDTO>(`/api/question-bank/${sel.id}/remix-practice`, {
                            count: practiceCount,
                            difficulty: remixDifficulty,
                            include_figures: includeFigures,
                          }),
                        );
                      }
                    }}
                  >
                    重新生成
                  </button>
                </div>
              )}
```

Wire options display if `q.options?.length`. Keep「去治理」link **above** this block.

- [ ] **Step 4: Run tests**

Run: `node --test src/utils/remixResultCopy.test.ts src/utils/remixUi.test.ts`  
Cwd: `frontend/`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/utils/remixResultCopy.ts frontend/src/utils/remixResultCopy.test.ts frontend/src/pages/QuestionBankPage.tsx
git commit -m "feat: show latest remix on bank detail instead of leaving for governance."
```

---

### Task 5: 工作台治理回归 + 失败不覆盖

**Files:**
- Modify: `backend/tests/test_remix_run.py`（若尚未覆盖失败保留）

- [ ] **Step 1: Failing test for failed second run**

```python
def test_failed_remix_keeps_previous_latest():
    with TestClient(app) as client:
        _, _, item_id, _ = _approved_structured(client)

        def ok(*args, **kwargs):
            return _questions(kwargs.get("n", 1), "成功稿")

        with patch("app.services.remix_run.generate_practice_set", side_effect=ok), patch(
            "app.services.remix_persist.render_practice_pdf", side_effect=_fake_render
        ), patch("app.services.remix_persist.render_answer_pdf", side_effect=_fake_render):
            j1 = client.post(f"/api/question-bank/{item_id}/remix-similar", json={"count": 1})
            client.get(f"/api/question-bank/remix-jobs/{j1.json()['job_id']}")

        def boom(*args, **kwargs):
            raise RuntimeError("nope")

        with patch("app.services.remix_run.generate_practice_set", side_effect=boom):
            j2 = client.post(f"/api/question-bank/{item_id}/remix-similar", json={"count": 1})
            polled = client.get(f"/api/question-bank/remix-jobs/{j2.json()['job_id']}")
            assert polled.json()["status"] == "failed"
        body = client.get(f"/api/question-bank/{item_id}").json()
        assert "成功稿" in body["latest_remix"]["questions"][0]["stem"]
```

If `generate_practice_set` raising becomes 500 instead of job failed, follow existing remix failure mapping in `_execute_remix` (it should `mark_failed`). Do not invent a new HTTP shape.

- [ ] **Step 2: Run to verify fail/pass**

Run: `python -m pytest tests/test_remix_run.py::test_failed_remix_keeps_previous_latest tests/test_governance_intake.py -q --tb=short`  
Cwd: `backend/`  
Expected: 失败用例按 TDD 先红后绿；intake 仍过（工作台仍建组）。

- [ ] **Step 3: Fix only if the failed-job mapping is wrong**

If POST of the second job 500s, wrap `run_*` in `_execute_remix` `except Exception` already — use the same `mark_failed` path that path 1 uses today. Do not broaden.

- [ ] **Step 4: Full remix + one intake smoke**

Run: `python -m pytest tests/test_remix_run.py tests/test_remix_api.py tests/test_remix_jobs.py tests/test_governance_intake.py -q --tb=short`  
Cwd: `backend/`  
Expected: PASS。不得再断言复刻成功必须有 `governance_group_id`。

- [ ] **Step 5: Commit if tests/code changed**

```bash
git add backend/tests/test_remix_run.py backend/app/api/question_bank_v23.py
git commit -m "test: failed remix keeps the previous preview; workbench intake still queues."
```

---

## Self-review vs spec

| Spec | Task |
|---|---|
| 不建待审组 | 1 |
| 文件下载 URL、题目在成功结果 | 1–2 |
| 只认最新 succeeded | 3 |
| failed 不覆盖 | 5 |
| 详情 latest_remix | 3 |
| 不跳治理、答案收起、重新生成、去治理下面 | 4 |
| 路径 2/3 同样 | 1（共用 persist） |
| 工作台仍进治理 | 5 |
| 不批量清旧组 | 不做 |
