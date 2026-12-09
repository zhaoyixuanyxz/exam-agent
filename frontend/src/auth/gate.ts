export const GATE_STORAGE_KEY = "exam-agent-gate";
export const GATE_USER = "zhu";
export const GATE_PASSWORD = "20020225";

type Reader = { getItem: (key: string) => string | null };
type Writer = { setItem: (key: string, value: string) => void };

export function isGateOpen(storage: Reader = localStorage): boolean {
  return storage.getItem(GATE_STORAGE_KEY) === "1";
}

export function tryOpenGate(user: string, password: string, storage: Writer = localStorage): boolean {
  if (user.trim() === GATE_USER && password === GATE_PASSWORD) {
    storage.setItem(GATE_STORAGE_KEY, "1");
    return true;
  }
  return false;
}