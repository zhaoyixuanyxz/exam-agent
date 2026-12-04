# GKP final review — Important fixes

**Branch:** `feat-us7-anthology-split` (base `6cad8a4`)  
**Date:** 2026-12-04

## Findings addressed

| # | Finding | Fix |
|---|---------|-----|
| 1 | Structured KP UI gated on `kpCatalog === null` | View/edit no longer waits for catalog. While loading: small「加载考点列表…」hint only. 生成考点 + 自填 always shown in edit mode. Search/save list only when `kpCatalog !== null && length > 0`. Empty catalog: `catalogEmptyMessage` only (no 去工作台). |
| 2 | 取消 missing when catalog empty + 更换 | 取消 moved outside the nonempty-catalog branch; shown whenever `questionKpKeys.length > 0` in edit UI. Sets `kpEditing` false with no POST. |
| 3 | LLM inside open `sync_session` | Generate path: short session loads stem/options/subject; session closes; `bank_kp_assign.default_generate_kp_name` runs outside DB; second session upserts via `assign_named_knowledge_point` (`link_raw_key="generated"`). Manual path unchanged (single session). Runtime module lookup preserves `monkeypatch.setattr(bank_kp_assign, "default_generate_kp_name", ...)`. |

## Files changed

- `frontend/src/pages/QuestionBankPage.tsx`
- `backend/app/api/question_bank_v23.py`

## Tests

From `backend/`:

```text
python -m pytest tests/test_question_bank_gate.py::test_post_knowledge_point_generate_injected tests/test_question_bank_gate.py::test_post_knowledge_point_name_empty_catalog tests/test_question_bank_gate.py::test_post_knowledge_point_blank_name_400 -q
```

**Result:** 3 passed

## Notes

- `_assert_bank_kp_context` dedupes load/permission checks for generate’s two sessions.
- `assign_generated_knowledge_point` still used elsewhere; route no longer calls it.