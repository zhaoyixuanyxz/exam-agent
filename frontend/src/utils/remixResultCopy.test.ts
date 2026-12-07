import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { REMIX_TIMEOUT_MSG } from "./remixResultCopy.ts";

describe("remix timeout copy", () => {
  it("does not send teachers to governance", () => {
    assert.equal(REMIX_TIMEOUT_MSG, "复刻超时，请稍后重试");
    assert.equal(REMIX_TIMEOUT_MSG.includes("治理"), false);
  });
});