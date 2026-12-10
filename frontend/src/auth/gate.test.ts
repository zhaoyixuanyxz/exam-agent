import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { GATE_STORAGE_KEY, isGateOpen, markGateOpen, markGateClosed } from "./gate.ts";

function mem(): {
  store: Record<string, string>;
  getItem: (k: string) => string | null;
  setItem: (k: string, v: string) => void;
  removeItem: (k: string) => void;
} {
  const store: Record<string, string> = {};
  return {
    store,
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => {
      store[k] = v;
    },
    removeItem: (k) => {
      delete store[k];
    },
  };
}

describe("login gate", () => {
  it("is closed when storage is empty", () => {
    assert.equal(isGateOpen(mem()), false);
  });

  it("markGateOpen sets flag without storing credentials", () => {
    const s = mem();
    markGateOpen(s);
    assert.equal(s.store[GATE_STORAGE_KEY], "1");
    assert.equal(Object.keys(s.store).length, 1);
    assert.equal(isGateOpen(s), true);
  });

  it("markGateClosed clears flag via removeItem", () => {
    const s = mem();
    markGateOpen(s);
    markGateClosed(s);
    assert.equal(isGateOpen(s), false);
    assert.equal(s.store[GATE_STORAGE_KEY], undefined);
  });

  it("markGateClosed clears flag when removeItem is missing", () => {
    const store: Record<string, string> = { [GATE_STORAGE_KEY]: "1" };
    const writer = {
      setItem: (k: string, v: string) => {
        store[k] = v;
      },
    };
    markGateClosed(writer);
    assert.equal(store[GATE_STORAGE_KEY], "");
    assert.equal(isGateOpen({ getItem: (k) => store[k] ?? null }), false);
  });
});