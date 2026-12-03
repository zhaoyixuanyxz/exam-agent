# Task 12 Report: governance page group review

## Summary

- Rewrote `frontend/src/pages/GovernancePage.tsx` to use `/api/governance/groups` (default pending queue) instead of legacy `question-bank` PATCH flow.
- Source filter: 全部 / 聊天 (`chat_generation`) / 结构化 (`structured_confirm`).
- Group detail via `GET /api/governance/groups/{id}`; member previews with `MathText`; optional attachment download link.
- Chat groups: group-level 通过本组 / 驳回本组 (`apiPost` approve/reject with `window.prompt` reject reason).
- Structured groups: 本卷全部通过/驳回 plus per-item 通过/驳回 for `pending_review` items.
- Empty list copy: **暂无待审组**.

## Build

| Command | Result |
|---------|--------|
| `npm run build` (`frontend/`) | **Success** (exit 0, `tsc -b && vite build`) |

## Commit

**SHA:** `052adf9`

**Message:** `feat: review governance groups on the governance page.`

---

## Fix: stale detail on group switch

- On `selectedId` change, call `setDetail(null)` immediately before fetching the new group so the prior group’s UI is not shown.
- `loadDetail` ignores responses when `selectedIdRef` no longer matches the requested `groupId` (avoids late responses overwriting the current selection).
- Detail panel and approve/reject actions render only when `detail.id === selectedId`; buttons use `actionsDisabled` (`busy || loadingDetail || !detailMatchesSelection`).

### Build (follow-up)

| Command | Result |
|---------|--------|
| `npm run build` (`frontend/`) | **Success** (exit 0) |

### Commit (follow-up)

**SHA:** _(see below after commit)_

**Message:** `fix: clear governance detail when switching pending groups.`