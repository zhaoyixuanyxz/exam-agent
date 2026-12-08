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
    assert.match(src, /structureReached && structureOpen/);
    assert.match(src, /practiceReached && practiceOpen/);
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

  it("renders StructuredResultPanel once and keeps chat scroller always present", () => {
    const panels = src.match(/<StructuredResultPanel/g);
    assert.equal(panels?.length, 1);
    assert.match(src, /ref=\{chatScrollRef\}/);
    assert.match(src, /max-md:max-h-\[min\(38vh,16rem\)\]/);
    assert.match(src, /overflow-x-hidden overflow-y-auto/);
    assert.match(src, /max-md:shrink-0/);
  });
});

describe("WorkbenchStageDrawer toggle control", () => {
  const drawer = readFileSync(
    join(dirname(fileURLToPath(import.meta.url)), "WorkbenchStageDrawer.tsx"),
    "utf8",
  );

  it("exposes a dedicated expand/collapse button", () => {
    assert.match(drawer, /<button[\s\S]*aria-expanded=\{open\}/);
    assert.match(drawer, /\{open \? "收起" : "展开"\}/);
    assert.match(drawer, /rounded-md border border-slate-300/);
  });
});
