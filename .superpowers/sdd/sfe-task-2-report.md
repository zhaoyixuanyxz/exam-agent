# Task 2 Report: 面板换成表单

## Status

**Complete.** JSON 高级编辑已移除；`draft` 为 `FormPaper`，保存走 `paperToParsed`。

## TDD

1. 先加 `structuredPanelContract.test.mjs` → 失败（含「高级编辑」、无 `paperFromParsed`）。
2. 改 `StructuredResultPanel.tsx` → 8 tests pass。

## Commits

- `a9cc12c` — `feat: edit structured papers in a form instead of JSON`

## Tests

```
node --test src/utils/structuredForm.test.ts src/components/structuredPanelContract.test.mjs
```

8 pass。`npx tsc -b` 在 `structuredForm.ts` 第 37 行 `base.push(t)` 报 TS2345；`const base: string[] = [...CANONICAL_QTYPES]` 可过（未纳入本任务 commit）。

## Concerns

- Task 1 未跑 `tsc -b`；建议在后续一行修 `qtypeSelectValues` 或跟进 commit。
- 未改合订 UI / 确认按钮 disabled 规则。

## Path

`frontend/src/components/StructuredResultPanel.tsx`, `frontend/src/components/structuredPanelContract.test.mjs`

## Fix (review: qtypeSelectValues TS2345)

Commit: `71403e4` — `fix: widen qtypeSelectValues base to string[] for tsc`

Change: `const base: string[] = [...CANONICAL_QTYPES]` in `qtypeSelectValues`.

```
cd frontend && node --test src/utils/structuredForm.test.ts src/components/structuredPanelContract.test.mjs
```

```
ℹ tests 8
ℹ pass 8
ℹ fail 0
```

```
cd frontend && npx tsc -b --pretty false
```

(exit 0, no diagnostics)

## Fix (review: qtype 选择 + save 400 JSON)

Commit: `6ec5fee` — `fix: choice qtype options and structured save error messages`

Changes:
- `qtypeHasOptions`: `单选`/`多选` prefix or string contains `选择` so `paperToParsed` keeps options for qtype `选择`.
- Export `messageFromHttpBody`; `StructuredResultPanel` save / confirm / single-ok use it instead of raw response text.
- Tests: round-trip `选择`; `client.test.ts` for FastAPI `detail`; contract asserts `messageFromHttpBody`.

```
cd frontend && node --test src/utils/structuredForm.test.ts src/api/client.test.ts src/components/structuredPanelContract.test.mjs
```

```
ℹ tests 12
ℹ pass 12
ℹ fail 0
```

```
cd frontend && npx tsc -b --pretty false
```

(exit 0, no diagnostics)