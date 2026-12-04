import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  catalogEmptyMessage,
  filterCanonicalByQuery,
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
  it("empty catalog copy", () => {
    assert.match(catalogEmptyMessage, /工作台/);
  });
  it("no match copy", () => {
    assert.match(noMatchMessage, /没有叫这个名字/);
  });
});