export const GATE_STORAGE_KEY = "exam-agent-gate";

type Reader = { getItem: (key: string) => string | null };
type Writer = { setItem: (key: string, value: string) => void; removeItem?: (key: string) => void };

export function isGateOpen(storage: Reader = localStorage): boolean {
  return storage.getItem(GATE_STORAGE_KEY) === "1";
}

export function markGateOpen(storage: Writer = localStorage): void {
  storage.setItem(GATE_STORAGE_KEY, "1");
}

export function markGateClosed(storage: Writer = localStorage): void {
  if (storage.removeItem) storage.removeItem(GATE_STORAGE_KEY);
  else storage.setItem(GATE_STORAGE_KEY, "");
}