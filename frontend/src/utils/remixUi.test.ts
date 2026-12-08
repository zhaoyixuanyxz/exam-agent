import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { remixActionForItem, similarApproachHint } from "./remixUi.ts";

describe("remixActionForItem", () => {
  it("similar on structured questions", () => {
    assert.equal(
      remixActionForItem({ kind: "structured_question", question_knowledge_point_keys: ["kp"] }),
      "similar",
    );
    assert.equal(remixActionForItem({ kind: "structured_question" }), "none");
  });
  it("explainer paper when keys exist", () => {
    assert.equal(
      remixActionForItem({ kind: "knowledge_explainer", paper_knowledge_point_keys: ["a"] }),
      "explainer",
    );
    assert.equal(
      remixActionForItem({ kind: "knowledge_explainer", paper_knowledge_point_keys: [] }),
      "none",
    );
  });
  it("practice only with single kp", () => {
    assert.equal(
      remixActionForItem({
        kind: "practice_questions",
        group_knowledge_point_key: "kp",
      }),
      "practice",
    );
    assert.equal(
      remixActionForItem({ kind: "practice_questions", group_knowledge_point_key: null }),
      "none",
    );
  });
  it("no remix on answers", () => {
    assert.equal(remixActionForItem({ kind: "practice_answers" }), "none");
  });
});

describe("similarApproachHint", () => {
  it("locks vs autonomous copy", () => {
    assert.equal(similarApproachHint(true), "将按解析里的思路复刻");
    assert.equal(similarApproachHint(false), "本题没有解析，将按考点出相似题");
  });
});