import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { messageFromHttpBody } from "./client.ts";

describe("messageFromHttpBody", () => {
  it("unwraps FastAPI string detail", () => {
    const body = JSON.stringify({ detail: "结构化数据格式不正确：缺少 sections" });
    assert.equal(
      messageFromHttpBody(body, "保存失败"),
      "结构化数据格式不正确：缺少 sections",
    );
  });

  it("falls back when detail is absent", () => {
    assert.equal(messageFromHttpBody("", "保存失败"), "保存失败");
    assert.equal(messageFromHttpBody("plain text", "保存失败"), "plain text");
  });
});