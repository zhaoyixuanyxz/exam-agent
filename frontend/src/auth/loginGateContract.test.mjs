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

  it("login form checks credentials and shows Chinese error", () => {
    assert.match(login, /tryOpenGate/);
    assert.match(login, /账号或密码不对/);
    assert.match(login, /type="password"/);
    assert.match(login, /登录/);
    assert.doesNotMatch(login, /\/api\/login/);
  });
});