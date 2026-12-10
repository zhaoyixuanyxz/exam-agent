import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, it } from "node:test";

const here = dirname(fileURLToPath(import.meta.url));
const app = readFileSync(join(here, "../App.tsx"), "utf8");
const login = readFileSync(join(here, "../pages/LoginPage.tsx"), "utf8");

describe("login gate in App", () => {
  it("renders LoginPage until the gate is open", () => {
    assert.match(app, /from "\.\/pages\/LoginPage"/);
    assert.match(app, /from "\.\/auth\/gate"/);
    assert.match(app, /isGateOpen/);
    assert.match(app, /<LoginPage/);
    assert.match(app, /<WorkspaceShell/);
    const loginIdx = app.indexOf("<LoginPage");
    const shellIdx = app.indexOf("<WorkspaceShell");
    assert.ok(loginIdx >= 0 && shellIdx > loginIdx);
  });

  it("login form posts to server login and shows Chinese error", () => {
    assert.match(login, /\/api\/login/);
    assert.match(login, /credentials:\s*"include"/);
    assert.match(login, /markGateOpen/);
    assert.match(login, /账号或密码不对/);
    assert.match(login, /type="password"/);
    assert.match(login, /登录/);
    assert.doesNotMatch(login, /tryOpenGate/);
    assert.match(login, /试卷工作台/);
    assert.match(login, /拆题、出考点、生成练习/);
    assert.match(login, /label: "拆题"/);
    assert.match(login, /label: "考点"/);
    assert.match(login, /label: "练习"/);
    assert.match(login, /✂️/);
    assert.match(login, /📌/);
    assert.match(login, /📝/);
  });
});