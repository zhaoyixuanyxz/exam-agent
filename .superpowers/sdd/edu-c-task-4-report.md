# Edu-C Task 4 Report: listing HTML parse + visible text cap

## Status

**Done.** `parse_listing_items` and `extract_visible_text` implemented per brief; no network / LLM.

## Files

| File | Action |
|------|--------|
| `backend/app/services/edu_policy_parse.py` | Created |
| `backend/tests/test_edu_policy_parse.py` | Created |

## Behavior

- **`ListingRow`**: `title`, `published_at: date | None`, `href` (relative links resolved via `urljoin` to source `listing_url`).
- **`parse_listing_items`**: `html.parser` collects `<a href>` titles; date from anchor text or ≤120 chars after `</a>` via `(\d{4}[-年./]\d{1,2}[-月./]\d{1,2})`; invalid dates → `None`.
- **`extract_visible_text`**: `trafilatura.extract(..., include_comments=False)`; on failure strips `script`/`style`, tags, collapses whitespace; returns `[:max_chars]` (default 6000).

## Tests

```text
python -m pytest tests/test_edu_policy_parse.py -v
1 passed
```

## Concerns

- Date regex may miss non-numeric Chinese date formats not in the pattern.
- Trafilatura may return empty on minimal HTML; fallback path covered by strip logic.
- Listing parser does not dedupe or filter; refresh layer handles that (Task 6+).

## Commit

Message: `feat: parse official listing HTML and cap visible article text`