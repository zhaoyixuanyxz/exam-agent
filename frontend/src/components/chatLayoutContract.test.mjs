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

  it("keeps artifact and split UI inside the chat scroller above the composer", () => {
    const composerMarker =
      "shrink-0 space-y-2 rounded-2xl border border-white/60 bg-white/80";
    const scrollStart = src.indexOf("ref={chatScrollRef}");
    const composerStart = src.indexOf(composerMarker);
    assert.ok(scrollStart >= 0 && composerStart > scrollStart);
    const leftColumnScroll = src.slice(scrollStart, composerStart);
    assert.match(leftColumnScroll, /<ArtifactCenter/);
    assert.match(leftColumnScroll, /按页拆分/);
    assert.ok(leftColumnScroll.includes("overflow-y-auto"));
    const bottomRefIdx = leftColumnScroll.indexOf("ref={bottomRef}");
    const artifactIdx = leftColumnScroll.indexOf("<ArtifactCenter");
    assert.ok(bottomRefIdx >= 0 && artifactIdx > bottomRefIdx);
  });

  it("scrolls the bottom sentinel with block end (not default start)", () => {
    const matches = src.match(/scrollIntoView\(\{[^}]*block:\s*["']end["']/g);
    assert.equal(matches?.length, 2, "both auto and smooth autoscroll must use block: end");
  });

  it("gives the structured preview column a definite height on narrow viewports", () => {
    assert.match(src, /max-md:h-\[min\(70vh,32rem\)\]/);
    assert.match(src, /md:h-full/);
  });
});