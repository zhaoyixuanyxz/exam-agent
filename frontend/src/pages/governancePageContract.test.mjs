import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, it } from "node:test";

const src = readFileSync(
  join(dirname(fileURLToPath(import.meta.url)), "GovernancePage.tsx"),
  "utf8",
);

describe("governance page copy and preview", () => {
  it("maps status and kind to Chinese in list and detail", () => {
    assert.match(src, /function sourceLabel/);
    assert.match(src, /function statusLabel/);
    assert.match(src, /function kindLabel/);
    assert.match(src, /\{sourceLabel\(g\.source\)\}/);
    assert.match(src, /\{statusLabel\(g\.status\)\}/);
    assert.match(src, /kindLabel\(item\.kind\)/);
    assert.match(src, /statusLabel\(item\.status\)/);
    assert.doesNotMatch(src, /\{g\.status\}/);
    assert.doesNotMatch(src, /\{item\.kind\}/);
    assert.doesNotMatch(src, /\{item\.status\}/);
  });

  it("lets every detail item expand preview and keep download", () => {
    assert.match(src, /<details/);
    assert.match(src, /暂无文本预览/);
    assert.match(src, /下载附件/);
    assert.match(src, /<MathText/);
    assert.doesNotMatch(src, /（无预览）/);
  });

  it("embeds PDF attachments in the item card at a readable height", () => {
    assert.match(src, /<iframe/);
    assert.match(src, /item\.download_url/);
    assert.match(src, /\.pdf/);
    assert.match(src, /h-\[min\(70vh,32rem\)\]/);
    assert.match(src, /open=\{expanded\}/);
    assert.match(src, /useState\(true\)/);
  });
});
