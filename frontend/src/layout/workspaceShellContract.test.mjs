import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, it } from "node:test";

const here = dirname(fileURLToPath(import.meta.url));
const shell = readFileSync(join(here, "WorkspaceShell.tsx"), "utf8");
const dockerfile = readFileSync(join(here, "../../../Dockerfile"), "utf8");
const compose = readFileSync(join(here, "../../../docker-compose.yml"), "utf8");
const chat = readFileSync(join(here, "../components/Chat.tsx"), "utf8");
const jobs = readFileSync(join(here, "../context/StreamJobsContext.tsx"), "utf8");
const sidebar = readFileSync(join(here, "../components/ConversationSidebar.tsx"), "utf8");

describe("workspace stays usable while generating", () => {
  it("keeps Chat mounted off the workbench so streams are not torn down", () => {
    assert.match(shell, /id="exam-workspace-stage"/);
    assert.match(shell, /onWorkbench \? "relative flex min-h-0 flex-1 flex-col overflow-hidden" : "hidden"/);
    assert.match(shell, /<Route path="\/workbench" element=\{null\} \/>/);
    assert.match(shell, /后台生成中/);
    assert.match(shell, /h-\[100dvh\]/);
  });

  it("does not auto-open the full-bleed practice board", () => {
    const auto = chat.slice(chat.indexOf("if (practiceReached && !practiceAutoRef.current)"));
    const block = auto.slice(0, auto.indexOf("}, [structureReached"));
    assert.match(block, /setPracticeOpen\(false\)/);
    assert.doesNotMatch(block, /setPracticeOpen\(true\)/);
  });

  it("does not open the mobile sidebar by default or paint every token on phones", () => {
    assert.match(sidebar, /useState\(false\)/);
    assert.match(jobs, /isStreamTokenLine/);
    assert.match(jobs, /shouldYieldStreamSlice/);
    assert.match(jobs, /setTimeout/);
    assert.match(jobs, /streaming: ""/);
  });

  it("installs a CJK font in the deploy image", () => {
    assert.match(dockerfile, /fonts-wqy-microhei/);
    assert.match(dockerfile, /KAITI_FONT_PATH=\/usr\/share\/fonts\/truetype\/wqy\/wqy-microhei.ttc/);
    assert.match(compose, /KAITI_FONT_PATH: \/usr\/share\/fonts\/truetype\/wqy\/wqy-microhei.ttc/);
  });
});
