import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, it } from "node:test";

const src = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "StructuredResultPanel.tsx"), "utf8");

describe("StructuredResultPanel form editor", () => {
  it("does not mount a JSON advanced editor", () => {
    assert.doesNotMatch(src, /高级编辑/);
    assert.doesNotMatch(src, /structured JSON/);
    assert.doesNotMatch(src, /JSON\.stringify\(j\.parsed_json/);
    assert.match(src, /paperFromParsed/);
    assert.match(src, /paperToParsed/);
    assert.match(src, /加一题/);
  });

  it("save errors use messageFromHttpBody not raw JSON", () => {
    assert.match(src, /messageFromHttpBody/);
    assert.doesNotMatch(src, /setSaveErr\(t \|\|/);
  });
});