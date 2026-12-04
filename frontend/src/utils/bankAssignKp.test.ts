import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  catalogEmptyMessage,
  fillBlankMessage,
  filterCanonicalByQuery,
  generateEmptyMessage,
  noMatchMessage,
} from "./bankAssignKp.ts";

describe("bankAssignKp", () => {
  const rows = [
    { id: "1", name: "二次根式", standard_key: "kp_sqrt" },
    { id: "2", name: "有理数", standard_key: "kp_rat" },
  ];
  it("filters by name", () => {
    const hit = filterCanonicalByQuery(rows, "根式");
    assert.equal(hit.length, 1);
    assert.equal(hit[0].id, "1");
  });
  it("empty catalog copy has no workbench-only requirement", () => {
    assert.equal(catalogEmptyMessage.includes("工作台"), false);
    assert.match(catalogEmptyMessage, /生成|自填/);
  });
  it("no match copy", () => {
    assert.match(noMatchMessage, /没有叫这个名字/);
  });
  it("fill blank copy", () => {
    assert.equal(fillBlankMessage, "请写下考点名字");
  });
  it("generate empty copy", () => {
    assert.equal(generateEmptyMessage, "没能识别考点，请自填或再试");
  });
});