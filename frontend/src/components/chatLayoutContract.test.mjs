import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, it } from "node:test";

const src = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "Chat.tsx"), "utf8");

describe("Chat workbench split layout", () => {
  it("uses a two-column workbench on md+", () => {
    assert.doesNotMatch(src, /max-w-3xl/);
    assert.match(src, /md:grid-cols-2/);
    assert.match(src, /StructuredResultPanel/);
  });
});