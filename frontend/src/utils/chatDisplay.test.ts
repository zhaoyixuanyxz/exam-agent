import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { displayUserMessageContent, textForChatDisplay } from "./chatDisplay.ts";

const PRACTICE_CFG =
  '【练习生成默认配置】{"question_count": 10, "difficulty": "medium", "output_mode": "questions_and_answers", "use_original_figures": false, "include_figures": true}\n' +
  "若本回合需要出题，调用 generate_chunk_practice_pdf 或 generate_chunk_practice_pdfs_batch 时，" +
  "须通过工具参数传入与上述一致的 difficulty、question_types_json（JSON 数组字符串）、" +
  "output_mode、use_original_figures、include_figures；题量以配置中的 question_count 为准（工具 question_count 应与其一致）。\n";

describe("displayUserMessageContent strips internal injections", () => {
  it("removes practice generate config and tool instruction block", () => {
    const raw =
      "【系统上下文】conversation_id=x；paper_id=y；本会话累计试卷材料份数=1。\n\n" +
      "初三、数学、选择题 10 道\n\n" +
      PRACTICE_CFG;
    const out = displayUserMessageContent(raw);
    assert.equal(out.includes("练习生成默认配置"), false);
    assert.equal(out.includes("generate_chunk_practice_pdf"), false);
    assert.equal(out.includes("question_types_json"), false);
    assert.match(out, /初三、数学/);
  });

  it("does not surface agent-only workflow instructions as the user bubble", () => {
    const raw =
      "请对当前目标材料：若尚未完成 save_alignment_metadata，请先向用户确认并保存年级、科目与题型数量；" +
      "在结构化结果已确认的前提下，调用 run_knowledge_analysis 完成考点分析。\n\n" +
      PRACTICE_CFG;
    const out = displayUserMessageContent(raw);
    assert.equal(out.includes("run_knowledge_analysis"), false);
    assert.equal(out.includes("练习生成默认配置"), false);
    assert.ok(out.length < 80);
  });
});

describe("textForChatDisplay strips echoed practice config", () => {
  it("hides config JSON when the model echoes it", () => {
    const raw =
      "初三、数学、题目分类有几道你已经很清楚了没错的\n\n" + PRACTICE_CFG;
    const out = textForChatDisplay(raw);
    assert.equal(out.includes("练习生成默认配置"), false);
    assert.equal(out.includes("generate_chunk_practice_pdf"), false);
    assert.match(out, /初三、数学/);
  });
});
