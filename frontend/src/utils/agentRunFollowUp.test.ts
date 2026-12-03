import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  actionsOnAgentRunSettled,
  shouldFollowServerAgentRun,
} from "./agentRunFollowUp.ts";

describe("agentRunFollowUp", () => {
  it("follows only when server still reports active", () => {
    assert.equal(shouldFollowServerAgentRun(true), true);
    assert.equal(shouldFollowServerAgentRun(false), false);
  });

  it("on settle must bump structured panel (not only chat thread)", () => {
    const a = actionsOnAgentRunSettled();
    assert.equal(a.reloadThread, true);
    assert.equal(a.reloadPapers, true);
    assert.equal(a.bumpStructuredPanel, true);
    assert.equal(a.notifyConversationActivity, true);
  });
});
