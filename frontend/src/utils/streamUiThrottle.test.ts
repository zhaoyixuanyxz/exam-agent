import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { clipStreamingDisplay, shouldFlushStreamUi, shouldPaintStreamTokens } from "./streamUiThrottle.ts";

describe("shouldFlushStreamUi", () => {
  it("throttles even when the tab is visible", () => {
    assert.equal(shouldFlushStreamUi(1000, 950, { hidden: false, visibleIntervalMs: 150 }), false);
    assert.equal(shouldFlushStreamUi(1000, 800, { hidden: false, visibleIntervalMs: 150 }), true);
  });

  it("uses a slower budget on coarse pointers so phones stay tappable", () => {
    assert.equal(shouldFlushStreamUi(1000, 200, { coarsePointer: true }), false);
    assert.equal(shouldFlushStreamUi(1000, 50, { coarsePointer: true }), true);
    assert.equal(shouldPaintStreamTokens(true), false);
    assert.equal(shouldPaintStreamTokens(false), true);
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
