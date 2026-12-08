# Task 4 Report: 话术扫描与回归

**Worktree:** `feat-us7-anthology-split`  
**Date:** 2026-12-07

## Step 1: Search agent and UI copy

Command (repo root):

```text
rg -n "多卷分析|/multi|multi-paper-analysis|MultiPaperAnalysis" backend/app frontend/src --glob "!**/noMultiPaper.test.mjs"
```

**Outcome:** Exit code 1 (no matches). Zero hits in `backend/app` and `frontend/src` (excluding `noMultiPaper.test.mjs`).

| Pattern | backend/app | frontend/src |
|---------|-------------|--------------|
| 多卷分析 | 0 | 0 |
| /multi | 0 | 0 |
| multi-paper-analysis | 0 | 0 |
| MultiPaperAnalysis | 0 | 0 |

**Agent prompt action:** None. `backend/app/agent/` has no steering copy for retired multi-paper analysis; files unchanged per brief.

**Commit:** Skipped (Step 1 changed no files).

## Step 2: Regression

### Backend (`cwd: backend/`)

Command (verbatim from brief):

```text
python -m pytest tests/test_multi_paper_retired.py tests/test_anthology_split_api.py tests/test_us8_anthology_first_set.py tests/test_us9_anthology_single_paper.py tests/test_question_bank_gate.py -v --tb=line
```

**Outcome:** **FAIL at collection** — exit code 4.

```text
ERROR: file or directory not found: tests/test_us9_anthology_single_paper.py
collected 0 items
```

`tests/test_us9_anthology_single_paper.py` is not present in this worktree (only referenced in plan/brief).

**Supplementary run** (same suite minus missing file, for diagnosability only):

```text
python -m pytest tests/test_multi_paper_retired.py tests/test_anthology_split_api.py tests/test_us8_anthology_first_set.py tests/test_question_bank_gate.py -v --tb=line
```

**Outcome:** exit code 1 — **24 passed, 1 failed** in 7.33s.

| Result | Test |
|--------|------|
| PASS | `test_multi_paper_retired.py::test_multi_paper_analysis_endpoint_gone` |
| PASS | `test_anthology_split_api.py` (10 tests) |
| FAIL | `test_us8_anthology_first_set.py::test_knowledge_analysis_refuses_parent_anthology_done` |
| PASS | `test_us8_anthology_first_set.py` (other 3 tests) |
| PASS | `test_question_bank_gate.py` (10 tests) |

Failure detail:

```text
AssertionError: assert ('父本' in '该材料为已切开的合订本原件，请改选切开后的子材料再出考点/练习。' or '套卷' in '...')
```

Location: `tests/test_us8_anthology_first_set.py:88` — test expects refusal message to contain `父本` or `套卷`; API returns updated copy without those tokens.

`tests/test_multi_paper_analysis.py`: confirmed absent (retired per Tasks 1–3).

### Frontend (`cwd: frontend/`)

```text
node --test src/layout/noMultiPaper.test.mjs
```

**Outcome:** **PASS** — 3/3 tests, exit 0 (~104ms).

```text
✔ WorkspaceShell has no /multi route or tab
✔ ConversationSidebar has no preview button hook
✔ UserGuidePage does not send teachers to /multi
```

```text
npx tsc -b --pretty false
```

**Outcome:** **PASS** — exit 0 (~5s).

## Step 3: Commit

No commit. Step 1 did not modify `backend/app/agent`.

## Spec coverage (Task 4)

| Item | Status |
|------|--------|
| Scan chat prompt / agent copy | Done — zero hits, no edits |
| Regression per brief | Ran verbatim; blocked by missing `test_us9_anthology_single_paper.py` |
| Frontend no-multi regression | PASS |
| Typecheck | PASS |

## Concerns

1. Add or restore `tests/test_us9_anthology_single_paper.py` so the brief’s pytest line can collect and run.
2. Align `test_knowledge_analysis_refuses_parent_anthology_done` with current refusal copy (`合订本原件` / `子材料`) or adjust product message to satisfy the test’s `父本`/`套卷` assertion.

## Final-review fixes

### Changes

- **`backend/app/main.py`**: After real API routers, register `/api` and `/api/{full_path:path}` tombstone routes (all common HTTP methods) that return **404**, so retired endpoints (e.g. `POST .../multi-paper-analysis`) are **404** even when `EXAM_AGENT_SERVE_STATIC=1` and the SPA `GET /{full_path:path}` fallback would otherwise yield **405**.
- **`backend/tests/test_multi_paper_retired.py`**: Shared `_assert_multi_paper_gone`; added `test_multi_paper_analysis_endpoint_gone_with_static_serving` (temp static dir + `importlib.reload` of `app.main`).
- **`README.md`**: Removed live **多卷分析** copy (tabs, scenario B, FAQ, diagrams); aligned tab/flow wording with `docs/用户操作指南.md` (资料源, 无多卷). Left V2_2/V2_3 audit files untouched.

### Covering tests

**Backend** (`cwd: backend/`)

```text
python -m pytest tests/test_multi_paper_retired.py -v --tb=short
```

**Outcome:** exit 0 — **2 passed** in ~4.4s.

| Result | Test |
|--------|------|
| PASS | `test_multi_paper_analysis_endpoint_gone` |
| PASS | `test_multi_paper_analysis_endpoint_gone_with_static_serving` |

**Frontend** (`cwd: frontend/`)

```text
node --test src/layout/noMultiPaper.test.mjs
```

**Outcome:** exit 0 — **3/3 passed** (~80ms).

**README:** `rg 多卷分析 README.md` — **0 matches** (no live tab instruction).