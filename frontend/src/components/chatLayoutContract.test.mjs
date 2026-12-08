import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, it } from "node:test";

const src = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "Chat.tsx"), "utf8");

describe("Chat workbench chat-first layout", () => {
  it("does not lock the workbench to a 1:1 two-column split", () => {
    assert.doesNotMatch(src, /max-w-3xl/);
    assert.doesNotMatch(src, /md:grid-cols-2/);
    assert.match(src, /WorkbenchStageDrawer/);
    assert.match(src, /StructuredResultPanel/);
    assert.match(src, /PracticeGenerateConfigPanel/);
  });

  it("gates structured and practice drawers on stage helpers", () => {
    assert.match(src, /structureStageReached/);
    assert.match(src, /practiceStageReached/);
    assert.match(src, /openStructureBoard/);
    assert.match(src, /openSetupBoard/);
    assert.match(src, /title="主流程与材料"/);
    assert.match(src, /练习生成偏好/);
    assert.match(src, /阶段工作/);
    assert.match(src, /hideBar/);
    assert.match(src, /openArtifactBoard/);
    assert.match(src, /openSplitBoard/);
    assert.match(src, /title="产物中心"/);
    assert.match(src, /title="按页拆分"/);
    assert.match(src, /\sinline\b/);
    assert.doesNotMatch(src, /openPracticeBoard/);
    assert.doesNotMatch(src, /试卷考点拆解助手/);
    assert.doesNotMatch(src, /✨ 多轮对话/);
    assert.match(src, /layout="board"/);
  });

  it("keeps artifacts in stage drawers and page-split between chat and composer", () => {
    const composerMarker =
      "shrink-0 space-y-2 rounded-2xl border border-white/60 bg-white/80";
    const scrollStart = src.indexOf("ref={chatScrollRef}");
    const composerStart = src.indexOf(composerMarker);
    assert.ok(scrollStart >= 0 && composerStart > scrollStart);
    const chatColumnScroll = src.slice(scrollStart, composerStart);
    assert.doesNotMatch(chatColumnScroll, /<ArtifactCenter/);
    assert.match(chatColumnScroll, /按页拆分/);
    assert.ok(chatColumnScroll.includes("overflow-y-auto"));
    assert.match(src, /<ArtifactCenter/);
    const chromeStart = src.indexOf('title="主流程与材料"');
    const artifactIdx = src.indexOf("<ArtifactCenter");
    const splitIdx = src.indexOf('title="按页拆分"');
    const stageIdx = src.indexOf("阶段工作");
    assert.ok(chromeStart >= 0 && artifactIdx > chromeStart && artifactIdx < scrollStart);
    assert.ok(stageIdx > chromeStart && stageIdx < scrollStart);
    assert.ok(splitIdx > scrollStart && splitIdx < composerStart);
  });

  it("scrolls the bottom sentinel with block end (not default start)", () => {
    const matches = src.match(/scrollIntoView\(\{[^}]*block:\s*["']end["']/g);
    assert.equal(matches?.length, 2, "both auto and smooth autoscroll must use block: end");
  });

  it("renders StructuredResultPanel once and keeps chat scroller always present", () => {
    const panels = src.match(/<StructuredResultPanel/g);
    assert.equal(panels?.length, 1);
    assert.match(src, /ref=\{chatScrollRef\}/);
    assert.doesNotMatch(src, /md:grid-cols-2/);
    assert.match(src, /min-h-0 flex-1 flex-col gap-3 overflow-y-auto/);
  });
});

describe("WorkbenchStageDrawer toggle control", () => {
  const drawer = readFileSync(
    join(dirname(fileURLToPath(import.meta.url)), "WorkbenchStageDrawer.tsx"),
    "utf8",
  );

  it("opens a closeable bulletin-board dialog", () => {
    assert.match(drawer, /createPortal/);
    assert.match(drawer, /role="dialog"/);
    assert.match(drawer, /关闭/);
    assert.match(drawer, /查看中/);
    assert.match(drawer, /收起/);
    assert.match(drawer, /hideBar/);
    assert.match(drawer, /inline/);
    assert.match(drawer, /fill/);
    assert.match(drawer, /h-full min-h-0 w-full/);
    assert.match(drawer, /exam-workspace-stage/);
    assert.match(drawer, /absolute inset-0 z-40/);
    assert.doesNotMatch(drawer, /document\.body\.style\.overflow/);
  });
});
