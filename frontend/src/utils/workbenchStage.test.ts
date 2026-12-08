import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { practiceStageReached, structureStageReached } from "./workbenchStage.ts";

describe("workbenchStage", () => {
  it("hides structured drawer until a paper has started structure", () => {
    assert.equal(structureStageReached(null, [{ key: "structure", state: "in_progress" }]), false);
    assert.equal(
      structureStageReached({ structured_confirm_status: "none" }, [
        { key: "structure", state: "not_started" },
      ]),
      false,
    );
    assert.equal(
      structureStageReached({ structured_confirm_status: "none" }, [
        { key: "structure", state: "in_progress" },
      ]),
      true,
    );
    assert.equal(structureStageReached({ structured_confirm_status: "pending" }, []), true);
    assert.equal(structureStageReached({ structured_confirm_status: "confirmed" }, []), true);
  });

  it("hides practice config until analyze or generate has started", () => {
    assert.equal(practiceStageReached([]), false);
    assert.equal(
      practiceStageReached([
        { key: "analyze", state: "not_started" },
        { key: "generate", state: "not_started" },
      ]),
      false,
    );
    assert.equal(practiceStageReached([{ key: "analyze", state: "in_progress" }]), true);
    assert.equal(practiceStageReached([{ key: "generate", state: "failed" }]), true);
  });
});
