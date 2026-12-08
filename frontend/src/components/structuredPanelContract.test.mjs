import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, it } from "node:test";

const src = readFileSync(
  join(dirname(fileURLToPath(import.meta.url)), "StructuredResultPanel.tsx"),
  "utf8",
);

describe("StructuredResultPanel preview only", () => {
  it("has no form editor or JSON dump", () => {
    assert.doesNotMatch(src, /高级编辑/);
    assert.doesNotMatch(src, /保存修改/);
    assert.doesNotMatch(src, /加一题/);
    assert.doesNotMatch(src, /paperToParsed/);
    assert.doesNotMatch(src, /method: "PATCH"/);
    assert.doesNotMatch(src, /paperFromParsed\(\s*\{\s*\}\s*\)/);
    assert.doesNotMatch(src, /paperFromParsed\([^)]*\?\?\s*\{\s*\}\)/);
    assert.match(src, /MathText/);
    assert.match(src, /重新结构化/);
    assert.match(src, /公式显示不对时/);
    assert.match(src, /还没有结构化结果/);
  });

  it("uses one scrollport for preview body under the panel title", () => {
    const titleIdx = src.indexOf("结构化结果");
    const scrollIdx = src.indexOf("min-h-0 flex-1 overflow-y-auto");
    assert.ok(titleIdx >= 0 && scrollIdx > titleIdx);
    const confirmIdx = src.indexOf("确认结构化结果");
    assert.ok(scrollIdx >= 0 && confirmIdx > scrollIdx);
    assert.equal([...src.matchAll(/overflow-y-auto/g)].length, 1);
  });

  it("numbers questions continuously across sections", () => {
    assert.equal([...src.matchAll(/let runningIndex/g)].length, 1);
    const idx = src.indexOf("let runningIndex");
    const perSection = src.indexOf("section.questions.map");
    assert.ok(idx < perSection, "runningIndex declared before section.questions.map");
    assert.doesNotMatch(
      src,
      /sections\.map\([\s\S]*?let runningIndex/,
      "runningIndex must not be declared inside sections.map",
    );
  });
});