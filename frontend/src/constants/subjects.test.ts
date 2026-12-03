import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { isTeacherSubject, TEACHER_SUBJECTS } from "./subjects.ts";

describe("TEACHER_SUBJECTS", () => {
  it("locks to math physics chemistry biology", () => {
    assert.deepEqual([...TEACHER_SUBJECTS], ["数学", "物理", "化学", "生物"]);
    assert.equal(isTeacherSubject("生物"), true);
    assert.equal(isTeacherSubject("英语"), false);
  });
});
