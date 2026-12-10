import { markGateClosed } from "../auth/gate.ts";

const USER_HEADER = "X-User-Id";
const DEFAULT_USER = "00000000-0000-4000-8000-000000000001";

function headers(extra?: Record<string, string>) {
  return {
    "Content-Type": "application/json",
    [USER_HEADER]: localStorage.getItem("exam-agent-user-id") || DEFAULT_USER,
    ...extra,
  };
}

async function assertOk(r: Response): Promise<void> {
  if (r.status === 401) {
    markGateClosed();
    throw new Error("未登录");
  }
  if (!r.ok) {
    const t = await r.text();
    throw new Error(messageFromHttpBody(t, r.statusText));
  }
}

export function messageFromHttpBody(text: string, fallback: string): string {
  const raw = (text || "").trim();
  if (!raw) return fallback;
  try {
    const j = JSON.parse(raw) as { detail?: unknown };
    if (typeof j.detail === "string" && j.detail.trim()) return j.detail.trim();
    if (Array.isArray(j.detail)) {
      const parts = j.detail
        .map((x) => {
          if (typeof x === "string") return x;
          if (x && typeof x === "object" && "msg" in x) return String((x as { msg: unknown }).msg);
          return "";
        })
        .filter(Boolean);
      if (parts.length) return parts.join("；");
    }
  } catch {
    /* not json */
  }
  return raw;
}

export async function apiGet<T = unknown>(path: string, params?: Record<string, string | number | undefined>) {
  const u = new URL(path, window.location.origin);
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v === undefined) continue;
      u.searchParams.set(k, String(v));
    }
  }
  const r = await fetch(u.toString(), {
    credentials: "include",
    headers: { [USER_HEADER]: localStorage.getItem("exam-agent-user-id") || DEFAULT_USER },
  });
  await assertOk(r);
  return (await r.json()) as T;
}

export async function apiPost<T = unknown>(path: string, body?: unknown) {
  const r = await fetch(path, {
    method: "POST",
    credentials: "include",
    headers: headers(),
    body: body ? JSON.stringify(body) : undefined,
  });
  await assertOk(r);
  return (await r.json()) as T;
}

export async function apiPatch<T = unknown>(path: string, body?: unknown) {
  const r = await fetch(path, {
    method: "PATCH",
    credentials: "include",
    headers: headers(),
    body: body ? JSON.stringify(body) : undefined,
  });
  await assertOk(r);
  return (await r.json()) as T;
}

export { DEFAULT_USER, USER_HEADER };