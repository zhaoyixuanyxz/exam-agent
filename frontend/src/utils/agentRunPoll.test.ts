import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { shouldReloadThreadWhileAgentActive } from "./agentRunPoll.ts";

describe("shouldReloadThreadWhileAgentActive", () => {
  it("does not reload thread on every active poll (only status check)", () => {
    assert.equal(shouldReloadThreadWhileAgentActive(), false);
  });
});
