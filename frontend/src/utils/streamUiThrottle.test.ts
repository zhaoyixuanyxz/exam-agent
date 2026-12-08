import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  clipStreamingDisplay,
  isStreamTokenLine,
  shouldFlushStreamUi,
  shouldPaintStreamTokens,
  shouldYieldStreamSlice,
} from "./streamUiThrottle.ts";

describe("shouldFlushStreamUi", () => {
  it("throttles even when the tab is visible", () => {
    assert.equal(shouldFlushStreamUi(1000, 950, { hidden: false, visibleIntervalMs: 150 }), false);
    assert.equal(shouldFlushStreamUi(1000, 800, { hidden: false, visibleIntervalMs: 150 }), true);
  });

  it("never paints stream tokens on desktop or phone", () => {
    assert.equal(shouldPaintStreamTokens(false), false);
    assert.equal(shouldPaintStreamTokens(true), false);
    assert.equal(shouldFlushStreamUi(1000, 0, { coarsePointer: false }), false);
    assert.equal(shouldFlushStreamUi(2500, 0, { coarsePointer: false }), true);
  });

  it("uses a longer interval when hidden, and force always flushes", () => {
    assert.equal(shouldFlushStreamUi(1000, 500, { hidden: true, hiddenIntervalMs: 2000 }), false);
    assert.equal(shouldFlushStreamUi(1000, 500, { hidden: true, force: true }), true);
  });
});

describe("clipStreamingDisplay", () => {
  it("keeps only the tail for oversized stream text", () => {
    const raw = "a".repeat(9000);
    const out = clipStreamingDisplay(raw, 8000);
    assert.equal(out.startsWith("…\n"), true);
    assert.equal(out.length <= 8002, true);
  });
});

describe("stream parse budget", () => {
  it("skips token lines without JSON.parse and yields after a short slice", () => {
    assert.equal(isStreamTokenLine('{"event":"token","data":{"t":"x"}}'), true);
    assert.equal(isStreamTokenLine('{"event":"status","data":{"message":"模型生成中…"}}'), false);
    assert.equal(shouldYieldStreamSlice(0, 5), false);
    assert.equal(shouldYieldStreamSlice(0, 6), true);
  });
});
