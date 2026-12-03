import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { hintLines, UNREAD_HINT } from "./eduPolicyCopy.ts";

describe("hintLines", () => {
  it("uses unread copy when status is unread", () => {
    assert.equal(UNREAD_HINT, "原文暂未能读取，请打开官网");
    const u = hintLines({ hints_status: "unread", exam_shift: null, item_mix: null, tutoring_focus: null });
    assert.deepEqual(u, [UNREAD_HINT, UNREAD_HINT, UNREAD_HINT]);
    const ok = hintLines({
      hints_status: "ok",
      exam_shift: "变了",
      item_mix: "变多",
      tutoring_focus: "多练",
    });
    assert.deepEqual(ok, ["变了", "变多", "多练"]);
  });
});