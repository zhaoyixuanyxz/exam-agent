import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { shouldAutoScrollToBottom, shouldScrollOnStreamTick } from "./chatScroll.ts";

describe("shouldAutoScrollToBottom", () => {
  it("scrolls only when the user is already near the bottom", () => {
    assert.equal(shouldAutoScrollToBottom(true), true);
    assert.equal(shouldAutoScrollToBottom(false), false);
  });
});

describe("shouldScrollOnStreamTick", () => {
  it("throttles stream-driven scrolling", () => {
    assert.equal(shouldScrollOnStreamTick(1000, 900, 400), false);
    assert.equal(shouldScrollOnStreamTick(1000, 500, 400), true);
  });
});
