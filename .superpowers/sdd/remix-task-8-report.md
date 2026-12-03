# Task 8 — Bank remix HTTP API

## Status
Done.

## Changes
- `backend/app/models/schemas.py`: `RemixSimilarRequest`, `RemixExplainerRequest`, `RemixPracticeRequest`, `RemixJobDTO`.
- `backend/app/api/question_bank_v23.py`: `GET /question-bank/remix-jobs/{job_id}` registered **before** `/{asset_id}`; three POST remix routes; sync `validate_*` then `create_running_job` + `BackgroundTasks` → `_execute_remix` (marks succeeded/failed).
- `backend/app/services/remix_run.py`: `validate_similar`, `validate_explainer_paper`, `validate_practice` (used by API and re-used at start of `run_*`).
- `backend/tests/test_remix_api.py`: count-in-explainer 400, pending 409, job poll shape, route not conflated with asset detail, busy 409.

## Explainer `count`
Raw `dict` body: if `"count" in body` → HTTP 400 `题数由考点个数决定，不能手改` (not 422).

## Tests
```text
pytest tests/test_remix_api.py tests/test_question_bank_gate.py -v  → 9 passed
pytest backend/ → 397 passed, 2 skipped, 1 failed (pre-existing test_vision_read)
```

## Concerns
- Validation runs twice on background `run_*` (acceptable; could share context later).
- Full suite still fails on unrelated `test_vision_read` (deepseek-flash vs deepseek_model alias).

## Not in commit
Unrelated dirty files: `edu_policy*`, other `.superpowers/sdd` reports.