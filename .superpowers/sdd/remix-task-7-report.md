# Task 7 Review: 三条生成路径（服务层）

**Range:** `4165897`..`ef0f3ae`  
**Reviewed commit:** `ef0f3ae` `feat: run bank remix similar, explainer paper, and single-kp paths.`  
**Verdict:** **Needs fixes**

Read-only review of `backend/app/services/remix_run.py` and `backend/tests/test_remix_run.py` against Task 7 brief + Spec B (`docs/superpowers/specs/2026-12-03-bank-remix-design.md`).

## Spec verdict (three paths)

| Constraint | Result |
|---|---|
| Similar: `structured_question` only | Pass (`assert_kind` → `KIND_STRUCTURED`) |
| Similar: lock approach + qtype | Pass (`extra_instructions` 【复刻锁】+ 题型; `allowed_qtypes=[qa.qtype]`) |
| Similar: count 1–10 | Pass (else 400); **copy is not in the spec table** (see below) |
| Similar: one practice PDF set | Pass (`persist_practice_set` once, `n=count`) |
| Explainer: `knowledge_explainer` | Pass |
| Explainer: N keys = N questions, one paper | Pass (one `generate_practice_set(..., n=1)` per kp; merge; persist once) |
| Explainer: empty group `knowledge_point_key` | Pass (`persist_practice_set(..., knowledge_point_key=None)`) |
| Explainer: no count from teacher | Pass (signature has no `count`; Task 8 owns the 400) |
| Practice: `practice_questions` + non-empty group key | Pass (empty → 409 multi-kp copy) |
| Practice: `difficulty` / `include_figures` from request | **Fail** — hardcoded `medium` / `True` |
| RemixError vs RemixJobFailed | Pass (gates → `RemixError`+status; near-dup/wrong n → `RemixJobFailed`) |
| Mock LLM in tests | Pass (`patch generate_practice_set`) |
| Intra-set near-dup (spec 成败 §3) | **Fail** on explainer (`peer` never filled) |
| Snapshot keys (spec 快照 table) | **Fail** — all three paths omit required keys |

## Error strings (exact)

Used correctly, with the right exception type / HTTP status:

| Copy | Where |
|---|---|
| `只能复刻已审核的内容` | `RemixError` 409 (`load_approved_item` / missing QA or paper) |
| `请从对应的题目或说明发起` | `RemixError` 409 (`assert_kind`) |
| `请先补考点再复刻` | `RemixError` 400 (similar empty keys; explainer empty list) |
| `请先把解析补成思路、解答、相关知识点` | `RemixError` 400 |
| `这份卷包含多个考点，请从考点说明整卷重出` | `RemixError` 409 |
| `与来源题过于接近，未入库` | `RemixJobFailed` |
| `生成失败，未入库` | `RemixJobFailed` (len ≠ count / N) |

Correctly **not** in this layer: `题数由考点个数决定，不能手改`; `已有复刻进行中` (Task 8 / jobs).

**Extra copy (not in spec table):** `题数须在 1 到 10 之间`. Brief requires 400 for out-of-range count but does not invent this sentence. Do not ship a teacher-visible string that is not in the error table; reuse a listed 400 or leave clamp-only to the API `Field(ge=1, le=10)`.

`RemixError.status_code` matches the Step 3 snippet (brief Step 1’s `http_status` is the same field).

## Must fix

### 1. Explainer intra-set near-duplicate is dead code

```python
peer: list[str] = []
# ... compare q to refs ...
for prev in peer:  # always empty
    if stem_too_similar(q.stem, prev):
        raise RemixJobFailed(_MSG_TOO_SIMILAR)
# never peer.append(q.stem); peer is reset every kp
```

Spec 成败: 新卷内部两道指纹相同或题干相似度 ≥ 0.8 → 整份失败, 零入库. Path 2 can persist N near-identical new stems.

Similar and practice **do** append peers. Explainer must accumulate `merged` stems (and fingerprint vs 比对照 / peers) across the loop.

Path 2/3 also skip `content_fingerprint` vs 比对照; similar uses `_reject_if_too_similar`. Align explainer/practice with that helper.

### 2. `run_practice` ignores spec path-3 knobs

Spec + Task 8 body: `{count, difficulty, include_figures}`. Spec test: count=2, **hard**, **include_figures=false**. Snapshot: `difficulty` / `include_figures` = 请求档 / 请求值.

Implementation:

```python
def run_practice(session, user, item_id, count: int) -> str:
    ...
    generate_practice_set(..., n=count, include_figures=True, difficulty="medium", ...)
    snapshot={"remix_kind": "knowledge_practice", "source_item_id": item_id, "count": count}
```

Task 8 cannot honor the API without changing this signature. Add `difficulty` and `include_figures` and pass them through generate + snapshot.

### 3. Snapshot missing spec keys

Spec 快照 table (all paths): `remix_kind`, `source_item_id`, `source_kind`, `approach_text`, `knowledge_point_keys`, `count`, `difficulty`, `qtype`, `include_figures`, `subject_label` / `grade_label`.

| Path | Written | Missing |
|---|---|---|
| similar | remix_kind, source_item_id, approach_text, count | source_kind, knowledge_point_keys, difficulty, qtype, include_figures, subject/grade |
| explainer | remix_kind, source_item_id, knowledge_point_keys, count, difficulty, include_figures | source_kind, approach_text (empty ok), subject/grade |
| practice | remix_kind, source_item_id, count | source_kind, knowledge_point_keys `[key]`, difficulty, include_figures, subject/grade |

Brief’s `{..., ...}` is the spec table, not a license to drop keys Task 9/UI/trace will read.

## Tests vs brief (8 cases)

| # | Brief | Test | Gap |
|---|---|---|---|
| 1 | kind mismatch → RemixError 409 | `test_kind_mismatch_raises_remix_error` | Pass |
| 2 | no 【思路】 → 400 | `test_structured_missing_approach` | Pass |
| 3 | similar 3 stems, pending, bank still 1 | `test_similar_success_creates_pending_group` | Pass |
| 4 | too close → RemixJobFailed, no new group | `test_similar_too_close_fails_without_new_group` | Pass |
| 5 | explainer 2 kps → 2× n=1 | `test_explainer_two_kps_calls_generate_twice` | Does **not** assert persist `knowledge_point_key is None` or snapshot keys |
| 6 | 0 kps → 400 补考点 | `test_explainer_no_kps_raises` | Pass (status_code not asserted) |
| 7 | practice empty group key → 409 | `test_practice_multi_kp_group_rejected` | Pass |
| 8 | practice count=2, key inherited | `test_practice_single_kp_count_two` | Pass for key; no hard / no figures-off |

Uncovered but implemented: similar empty `knowledge_point_keys_json`; wrong generated length → `生成失败，未入库`. Fine as extra.

LLM is mocked. Persist is **not** mocked (brief allowed patching it); tests patch `render_*` instead and hit real `persist_practice_set`. Acceptable.

## What is fine (do not regress)

- `load_approved_item` → `load_approved_bank_item`; None → 409 listed copy.
- Similar: figures from `如图` / `如下图` / `右图`; `extract_approach_text`; first kp name from analysis; `n != count` → job failed; persist `keys[0]`.
- Explainer extra_instructions exact: `本题必须只考该考点，题面不得照抄原卷。`
- `source_stems_for_kp` filters `QuestionAsset.knowledge_point_keys_json`.
- Practice empty key 409 before generate.

## Assessment

**Needs fixes.** Do not treat Task 7 as closed until:

1. Explainer (and preferably all paths) reject intra-set near-dups / fingerprint hits with `与来源题过于接近，未入库`.
2. `run_practice` takes and applies `difficulty` + `include_figures`.
3. Snapshots include the spec table keys (at least `knowledge_point_keys`, `difficulty`, `include_figures`, `source_kind`).
4. No teacher-visible copy outside the spec table (`题数须在 1 到 10 之间`).
5. Tests assert explainer group key is `None` and practice generate kwargs for difficulty/figures.

After that, Task 8 can map HTTP 400/409 vs job `failed` without rewriting the service contract.

---

## Fix verification (review findings)

Applied: explainer `accepted_stems` cross-kp peer check; `run_practice(difficulty, include_figures)`; full spec snapshot keys on all paths; out-of-range count → `RemixError` 400 with `生成失败，未入库`.

```text
cd backend && pytest tests/test_remix_run.py -v

============================= test session starts =============================
collected 8 items

tests/test_remix_run.py::test_kind_mismatch_raises_remix_error PASSED
tests/test_remix_run.py::test_structured_missing_approach PASSED
tests/test_remix_run.py::test_similar_success_creates_pending_group PASSED
tests/test_remix_run.py::test_similar_too_close_fails_without_new_group PASSED
tests/test_remix_run.py::test_explainer_two_kps_calls_generate_twice PASSED
tests/test_remix_run.py::test_explainer_no_kps_raises PASSED
tests/test_remix_run.py::test_practice_multi_kp_group_rejected PASSED
tests/test_remix_run.py::test_practice_single_kp_count_two PASSED

======================= 8 passed, 78 warnings in 5.85s ========================
```
