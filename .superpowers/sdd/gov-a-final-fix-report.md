# Gov-A final review fixes

## Scope

- Per-generation practice/knowledge PDF paths (`generation_id` suffix)
- Knowledge PDF: append new `Artifact` rows (no in-place replace)
- Default governance list: exclude `partial` groups with no `pending_review` members
- Delete artifact/conversation: purge governance rows in same transaction
- `GovernancePage.loadGroups`: fetch all pages when `total > page_size`

## Pytest (`backend/`)

```
361 passed, 2 skipped, 1 failed, 434 warnings in 57.02s
```

| Result | Test |
|--------|------|
| FAIL (pre-existing / unrelated) | `tests/test_vision_read.py::test_read_image_text_uses_deepseek_flash_not_chat` |
| PASS (new) | `tests/test_governance_final_fix.py` (4) |

New regression coverage:

- `test_approved_practice_path_not_overwritten_by_second_generation`
- `test_default_list_excludes_partial_without_pending_members`
- `test_delete_artifact_removes_approved_chat_bank_item`
- `test_delete_conversation_removes_approved_chat_bank_item`

## Commit

- SHA: `32aeb10`
- Message: `fix: isolate chat PDF paths per generation and tighten the pending queue.`