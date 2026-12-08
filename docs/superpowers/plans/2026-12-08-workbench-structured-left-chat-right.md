# 工作台左结构化右完整聊天 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 练习配置与结构化预览在左列，右列只留完整聊天；窄屏上左列、下聊天。

**Architecture:** 只改 `Chat.tsx` 两列 DOM 顺序与限高 class。对齐 + 练习配置仍 `shrink-0`；其下 `StructuredResultPanel` 自己滚。聊天记录、合订拆分页、底部输入整列搬到右列。不抽新布局组件、不改列宽、不改后端。

**Tech Stack:** React 18、Tailwind、`frontend/` 下 `node --test` 源码契约测试。

**Spec:** `docs/superpowers/specs/2026-12-08-workbench-structured-left-chat-right-design.md`

## Global Constraints

- 只动 `frontend/src/components/Chat.tsx` 分栏结构与滚动 class；可改 `frontend/src/components/chatLayoutContract.test.mjs`。
- 不改 `StructuredResultPanel` 内容、练习配置字段、对齐面板、后端、侧栏。
- 合订拆分页控件必须仍在含 `chatScrollRef` 的聊天列里（现网已在滚动区内，跟着聊天列走即可）。
- `md` 起 `grid-cols-2` 约 1:1；窄屏同一 DOM 上下叠。
- 左列预览与右列聊天滚动区各自 `max-md:h-[min(70vh,32rem)]`。
- 前端：`frontend/` 下 `node --test src/components/chatLayoutContract.test.mjs`；`npx tsc -b --pretty false` 退出 0。

---

## File map

- Modify: `frontend/src/components/chatLayoutContract.test.mjs`
- Modify: `frontend/src/components/Chat.tsx`（约 720–1125 的 grid 两列）
- Do not modify: `StructuredResultPanel.tsx`、`PracticeGenerateConfigPanel.tsx`、`AlignmentChoicePanel.tsx`、backend

---

### Task 1: 布局契约改为「左配置+预览、右聊天」

**Files:**
- Modify: `frontend/src/components/chatLayoutContract.test.mjs`

- [ ] **Step 1: Rewrite the layout contract so current Chat.tsx fails**

Replace `frontend/src/components/chatLayoutContract.test.mjs` with:

```js
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, it } from "node:test";

const src = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "Chat.tsx"), "utf8");

describe("Chat workbench split layout", () => {
  it("uses a two-column workbench on md+", () => {
    assert.doesNotMatch(src, /max-w-3xl/);
    assert.match(src, /md:grid-cols-2/);
    assert.match(src, /StructuredResultPanel/);
  });

  it("puts alignment, practice config, then structured preview before the chat scroller", () => {
    const alignIdx = src.indexOf("<AlignmentChoicePanel");
    const practiceIdx = src.indexOf("<PracticeGenerateConfigPanel");
    const panelIdx = src.indexOf("<StructuredResultPanel");
    const scrollIdx = src.indexOf("ref={chatScrollRef}");
    assert.ok(alignIdx >= 0 && practiceIdx > alignIdx);
    assert.ok(panelIdx > practiceIdx);
    assert.ok(scrollIdx > panelIdx);
    const leftStack = src.slice(alignIdx, panelIdx);
    assert.doesNotMatch(leftStack, /ref=\{chatScrollRef\}/);
  });

  it("keeps artifact and split UI inside the chat scroller above the composer", () => {
    const composerMarker =
      "shrink-0 space-y-2 rounded-2xl border border-white/60 bg-white/80";
    const scrollStart = src.indexOf("ref={chatScrollRef}");
    const composerStart = src.indexOf(composerMarker);
    assert.ok(scrollStart >= 0 && composerStart > scrollStart);
    const chatColumnScroll = src.slice(scrollStart, composerStart);
    assert.match(chatColumnScroll, /<ArtifactCenter/);
    assert.match(chatColumnScroll, /按页拆分/);
    assert.ok(chatColumnScroll.includes("overflow-y-auto"));
    const bottomRefIdx = chatColumnScroll.indexOf("ref={bottomRef}");
    const artifactIdx = chatColumnScroll.indexOf("<ArtifactCenter");
    assert.ok(bottomRefIdx >= 0 && artifactIdx > bottomRefIdx);
  });

  it("scrolls the bottom sentinel with block end (not default start)", () => {
    const matches = src.match(/scrollIntoView\(\{[^}]*block:\s*["']end["']/g);
    assert.equal(matches?.length, 2, "both auto and smooth autoscroll must use block: end");
  });

  it("gives preview and chat scroller a definite height on narrow viewports", () => {
    const hits = src.match(/max-md:h-\[min\(70vh,32rem\)\]/g);
    assert.equal(hits?.length, 2, "preview column and chat scroller each need the narrow max height");
    assert.match(src, /md:h-full/);
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `node --test src/components/chatLayoutContract.test.mjs`  
Working directory: `frontend/`

Expected: FAIL。`puts alignment...`：现网 `chatScrollRef` 在 `StructuredResultPanel` 之前。`gives preview and chat...`：现网只有一处 `max-md:h-[min(70vh,32rem)]`。

- [ ] **Step 3: Commit the failing contract**

PowerShell:

```powershell
git add frontend/src/components/chatLayoutContract.test.mjs
git commit -m "test: require structured preview left of the full chat column"
```

---

### Task 2: 对调 Chat 两列 DOM

**Files:**
- Modify: `frontend/src/components/Chat.tsx`

**Interfaces:**
- 左列：`AlignmentChoicePanel` + `PracticeGenerateConfigPanel` + `StructuredResultPanel`
- 右列：`chatScrollRef` 消息区（含 `ArtifactCenter`、合订拆分页）+ 底部 composer

- [ ] **Step 1: Restructure the grid children in `Chat.tsx`**

在 `frontend/src/components/Chat.tsx` 中，从 `<div className="grid min-h-0 flex-1 grid-cols-1 gap-3 md:grid-cols-2">` 起到该 grid 闭合，换成下面结构。页头、步骤条、`MaterialSelector` 不动。气泡、发送、合订按钮的 **JSX 内容原样剪切**，只改包裹层。

左列：对齐/练习仍 `shrink-0`；其下预览外包一层，把现网右列的限高 class 挪过来。

右列：把现网左列里「`chatScrollRef` 滚动区 + composer」整段搬过来。给滚动区补上 `max-md:h-[min(70vh,32rem)] md:h-full`（与预览外包同一档）。composer 仍 `shrink-0`，不要包进滚动区。

目标骨架（`...` 表示现有子树原样保留）：

```tsx
      <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 md:grid-cols-2">
        <div className="flex min-h-0 min-w-0 flex-col gap-3">
          <div className="shrink-0 space-y-3">
            <AlignmentChoicePanel
              conversationId={conversationId}
              paperId={targetPaperId}
              refreshKey={v2Tick}
              busy={busy}
              onSaved={() => setV2Tick((t) => t + 1)}
            />
            <PracticeGenerateConfigPanel
              value={practiceConfig}
              onChange={setPracticeConfig}
              disabled={busy}
            />
          </div>
          <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden max-md:h-[min(70vh,32rem)] md:h-full">
            <StructuredResultPanel
              conversationId={conversationId}
              paperId={targetPaperId}
              refreshKey={v2Tick}
              onAfterSave={() => setV2Tick((t) => t + 1)}
              onRestructure={handleRestructure}
              busy={busy}
            />
          </div>
        </div>

        <div className="flex min-h-0 min-w-0 flex-col gap-3">
          <div
            ref={chatScrollRef}
            className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto rounded-2xl border border-slate-200/80 bg-paper/90 p-4 shadow-inner max-md:h-[min(70vh,32rem)] md:h-full"
            onScroll={() => {
              const el = chatScrollRef.current;
              if (!el) return;
              nearBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
            }}
          >
            {/* 现有空态、bubbles、streaming、bottomRef、ArtifactCenter、splitTarget 整块，不要改逻辑 */}
          </div>
          <div className="shrink-0 space-y-2 rounded-2xl border border-white/60 bg-white/80 p-3 shadow-md backdrop-blur">
            {/* 现有 sourceType / URL / 选文件 / textarea / 发送，不要改逻辑 */}
          </div>
        </div>
      </div>
```

禁止：

- 再留一份 `StructuredResultPanel` 或聊天列。
- 把练习配置或对齐面板放到 `chatScrollRef` 之后。
- 改 `send`、bootAction、`MathText`、确认按钮。

- [ ] **Step 2: Run tests and tsc**

Working directory: `frontend/`

```
node --test src/components/chatLayoutContract.test.mjs
npx tsc -b --pretty false
```

Expected: 契约四条 PASS（含 2 处 `max-md:h-[min(70vh,32rem)]`）；tsc 退出 0。

- [ ] **Step 3: Commit**

PowerShell:

```powershell
git add frontend/src/components/Chat.tsx
git commit -m "feat: put structured preview beside practice config, chat on the right"
```

---

## Spec coverage

| Spec | Task |
|---|---|
| md+ 左配置+结构化、右完整聊天 | 2 |
| 窄屏上左列下聊天（同一 DOM） | 2 |
| 预览与聊天各自 `min(70vh,32rem)` 内部滚 | 1 契约 + 2 class |
| 未选材料左栏「先选一份材料」 | 不改面板；仍传 `paperId={targetPaperId}` |
| 合订拆分在右栏聊天列 | 2 整段随 `chatScrollRef` 搬家；1 契约 `按页拆分` |
| 预览仍只读 | 不改 `StructuredResultPanel.tsx` |
| 不改列宽/抽屉/后端 | 两任务都不改 |

## Placeholder scan

无 TBD；契约断言写全；`Chat.tsx` 骨架含完整 class 与 props。
