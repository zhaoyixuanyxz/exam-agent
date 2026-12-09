import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { GATE_STORAGE_KEY, isGateOpen, tryOpenGate } from "./gate.ts";

function mem(): { store: Record<string, string>; getItem: (k: string) => string | null; setItem: (k: string, v: string) => void } {
  const store: Record<string, string> = {};
  return {
    store,
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => {
      store[k] = v;
    },
  };
}

describe("login gate", () => {
  it("is closed when storage is empty", () => {
    assert.equal(isGateOpen(mem()), false);
  });

  it("opens only for zhu / 20020225 and stores flag not password", () => {
    const s = mem();
    assert.equal(tryOpenGate("zhu", "20020225", s), true);
    assert.equal(s.store[GATE_STORAGE_KEY], "1");
    assert.equal(Object.values(s.store).includes("20020225"), false);
    assert.equal(isGateOpen(s), true);
  });

  it("rejects wrong or empty credentials", () => {
    const s = mem();
    assert.equal(tryOpenGate("zhu", "wrong", s), false);
    assert.equal(tryOpenGate("", "20020225", s), false);
    assert.equal(tryOpenGate("zhu", "", s), false);
    assert.equal(isGateOpen(s), false);
  });
});