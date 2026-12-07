import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  LOGIN_HINT,
  PAGE_INTRO,
  PAGE_TITLE,
} from "./resourceDirectoryCopy.ts";

describe("resourceDirectoryCopy", () => {
  it("states outbound only", () => {
    assert.equal(PAGE_TITLE, "资料源");
    assert.match(PAGE_INTRO, /外链/);
    assert.match(PAGE_INTRO, /不镜像/);
    assert.match(PAGE_INTRO, /数理化生/);
    assert.match(PAGE_INTRO, /登录或付费/);
    assert.match(PAGE_INTRO, /版权/);
    assert.match(PAGE_INTRO, /每年核对/);
    assert.equal(LOGIN_HINT, "打开后可能需要登录或注册");
  });
});