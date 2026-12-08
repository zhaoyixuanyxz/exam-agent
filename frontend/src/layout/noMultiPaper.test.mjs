import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, it } from "node:test";

const dir = dirname(fileURLToPath(import.meta.url));

function read(name) {
  return readFileSync(join(dir, name), "utf8");
}

describe("multi-paper comparison UI retired", () => {
  it("WorkspaceShell has no /multi route or tab", () => {
    const src = read("WorkspaceShell.tsx");
    assert.doesNotMatch(src, /to="\/multi"/);
    assert.doesNotMatch(src, /path="\/multi"/);
    assert.doesNotMatch(src, /多卷分析/);
    assert.doesNotMatch(src, /MultiPaperAnalysisPrototype/);
    assert.doesNotMatch(src, /onOpenMultiPaper/);
  });

  it("ConversationSidebar has no preview button hook", () => {
    const src = readFileSync(join(dir, "../components/ConversationSidebar.tsx"), "utf8");
    assert.doesNotMatch(src, /onOpenMultiPaper/);
    assert.doesNotMatch(src, /多卷分析/);
  });

  it("UserGuidePage does not send teachers to /multi", () => {
    const src = readFileSync(join(dir, "../pages/UserGuidePage.tsx"), "utf8");
    assert.doesNotMatch(src, /\/multi/);
    assert.doesNotMatch(src, /多卷分析/);
    assert.doesNotMatch(src, /比卷/);
  });
});