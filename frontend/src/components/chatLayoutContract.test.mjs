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