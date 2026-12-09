import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { normalizeStemMathDelimiters, segmentStemMath } from "./mathStem.ts";

describe("normalizeStemMathDelimiters", () => {
  it("converts paren delimiters to dollar form", () => {
    const out = normalizeStemMathDelimiters(String.raw`点\(E\)在\(BC\)上`);
    assert.equal(out.includes(String.raw`\(`), false);
    assert.equal(out.includes("$E$"), true);
    assert.equal(out.includes("$BC$"), true);
  });
});

describe("segmentStemMath", () => {
  it("splits Chinese prose and inline math", () => {
    const segs = segmentStemMath("计算：$\\sqrt{18}-3\\sqrt{2}$ 的结果是");
    assert.equal(segs.some((s) => s.kind === "inline" && s.value.includes("sqrt")), true);
    assert.equal(segs.some((s) => s.kind === "text" && s.value.includes("计算")), true);
  });

  it("does not treat dollar pairs that contain Chinese as math", () => {
    const t =
      "已知抛物线 $y = ax + bx + c$ 经过点 $(1, 0)$、$(3, 0)$、$( 求 $a$、$b$、$c$ 的值。";
    const segs = segmentStemMath(t);
    assert.equal(
      segs.some((s) => s.kind === "inline" && s.value.includes("求")),
      false,
    );
    assert.equal(
      segs.some((s) => s.kind === "text" && s.value.includes("求")),
      true,
    );
    const joined = segs.map((s) => s.value).join("");
    assert.equal(joined.includes("的值"), true);
  });
});
