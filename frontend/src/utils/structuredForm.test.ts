import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  canDeleteQuestion,
  newBlankQuestion,
  paperFromParsed,
  paperToParsed,
  qtypeHasOptions,
  qtypeSelectValues,
} from "./structuredForm.ts";

const sample = {
  title: "2021卷",
  sections: [
    {
      title: "一、选择",
      questions: [
        {
          order_index: 1,
          qtype: "选择题",
          stem: "题干A",
          options: ["A", "B"],
          blocks: [{ type: "image_ref", ref: "f1", content: "" }],
          answer: "A",
        },
      ],
    },
    {
      title: "二、填空",
      questions: [
        {
          order_index: 2,
          qtype: "填空",
          stem: "题干B",
          options: [],
          blocks: [],
        },
      ],
    },
  ],
};

describe("qtypeHasOptions", () => {
  it("choice types show options", () => {
    assert.equal(qtypeHasOptions("单选"), true);
    assert.equal(qtypeHasOptions("多选"), true);
    assert.equal(qtypeHasOptions("选择题"), true);
    assert.equal(qtypeHasOptions("选择"), true);
    assert.equal(qtypeHasOptions("单选题"), true);
    assert.equal(qtypeHasOptions("填空"), false);
    assert.equal(qtypeHasOptions("判断"), false);
  });
});

describe("qtypeSelectValues", () => {
  it("canonical five plus unknown current", () => {
    const v = qtypeSelectValues("选择题");
    assert.deepEqual(v.slice(0, 5), ["单选", "多选", "填空", "简答", "判断"]);
    assert.equal(v.includes("选择题"), true);
  });
});

describe("roundtrip", () => {
  it("keeps title sections stem options and blocks", () => {
    const draft = paperFromParsed(sample);
    assert.equal(draft.title, "2021卷");
    assert.equal(draft.sections.length, 2);
    const back = paperToParsed(draft);
    assert.equal(back.title, "2021卷");
    assert.equal(back.sections[0].questions[0].stem, "题干A");
    assert.deepEqual(back.sections[0].questions[0].options, ["A", "B"]);
    assert.deepEqual(back.sections[0].questions[0].blocks, sample.sections[0].questions[0].blocks);
    assert.equal(back.sections[0].questions[0].answer, "A");
    assert.equal(back.sections[0].questions[0].order_index, 1);
    assert.equal(back.sections[1].questions[0].order_index, 2);
  });

  it("reindexes after delete", () => {
    const draft = paperFromParsed(sample);
    draft.sections[0].questions = [];
    const back = paperToParsed(draft);
    assert.equal(back.sections[1].questions[0].order_index, 1);
    assert.equal(back.sections[1].questions[0].stem, "题干B");
  });

  it("new question has empty blocks", () => {
    const draft = paperFromParsed(sample);
    draft.sections[1].questions.push(newBlankQuestion());
    const back = paperToParsed(draft);
    assert.equal(back.sections[1].questions[1].order_index, 3);
    assert.deepEqual(back.sections[1].questions[1].blocks, []);
    assert.equal(back.sections[1].questions[1].qtype, "填空");
  });

  it("qtype 选择 keeps options on round-trip", () => {
    const withChoice = {
      title: "卷",
      sections: [
        {
          title: "一、选择",
          questions: [
            {
              order_index: 1,
              qtype: "选择",
              stem: "题干",
              options: ["甲", "乙"],
              blocks: [],
            },
          ],
        },
      ],
    };
    const draft = paperFromParsed(withChoice);
    assert.deepEqual(draft.sections[0].questions[0].options, ["甲", "乙"]);
    const back = paperToParsed(draft);
    assert.deepEqual(back.sections[0].questions[0].options, ["甲", "乙"]);
  });

  it("choice to fill drops options on serialize", () => {
    const draft = paperFromParsed(sample);
    draft.sections[0].questions[0].qtype = "填空";
    const back = paperToParsed(draft);
    assert.deepEqual(back.sections[0].questions[0].options, []);
  });
});

describe("canDeleteQuestion", () => {
  it("blocks deleting the last remaining question", () => {
    const draft = paperFromParsed(sample);
    assert.equal(canDeleteQuestion(draft), true);
    draft.sections[1].questions = [];
    assert.equal(canDeleteQuestion(draft), false);
    draft.sections[0].questions = [];
    assert.equal(canDeleteQuestion(draft), false);
  });
});