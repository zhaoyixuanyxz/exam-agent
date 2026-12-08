# workbench-split-structured-preview — final fix report

Date: 2026-12-07

## Commit

- `3ff5427` — fix: workbench preview scroll, empty parse, and autoscroll

## Changes

1. **Autoscroll** — `bottomRef` sits immediately after the streaming/status bubble, before `ArtifactCenter` and the 按页拆分 card; existing `nearBottomRef` + `shouldAutoScrollToBottom` unchanged.
2. **Empty parse preview** — `StructuredResultPanel` walks `parsed_json.sections` via `previewSectionsFromParsed`; shows 「还没有结构化结果」 when missing/empty; no `paperFromParsed` / no invented blank 填空; stable `section-${si}` / `q-${si}-${qi}` keys.
3. **Right column scroll** — single `min-h-0 flex-1 overflow-y-auto` scrollport under the panel title (summary, banners, questions, confirm); Chat right wrapper `max-md:h-[min(70vh,32rem)] md:h-full overflow-hidden`.

## Commands (from `frontend/`)

```bash
node --test src/components/chatLayoutContract.test.mjs src/components/structuredPanelContract.test.mjs src/utils/structuredForm.test.ts
npx tsc -b --pretty false
```

## Output

```
▶ Chat workbench split layout
  ✔ uses a two-column workbench on md+
  ✔ keeps artifact and split UI inside the chat scroller above the composer
  ✔ gives the structured preview column a definite height on narrow viewports
✔ Chat workbench split layout
▶ StructuredResultPanel preview only
  ✔ has no form editor or JSON dump
  ✔ uses one scrollport for preview body under the panel title
  ✔ numbers questions continuously across sections
✔ StructuredResultPanel preview only
▶ qtypeHasOptions … ✔
▶ qtypeSelectValues … ✔
▶ roundtrip … ✔ (5 tests)
▶ canDeleteQuestion … ✔
ℹ tests 14 | pass 14 | fail 0
```

`tsc -b --pretty false` — exit 0 (no diagnostics).

## Not touched

- Backend
- `structuredForm.ts` / `structuredForm.test.ts` behavior
- Form PATCH / 保存修改