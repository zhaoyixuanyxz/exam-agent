import { FormEvent, useState } from "react";

import { markGateOpen } from "../auth/gate";

const CHIPS = [
  { label: "拆题", emoji: "✂️", className: "border-sky-200 bg-sky-50 text-sky-800" },
  { label: "考点", emoji: "📌", className: "border-amber-200 bg-amber-50 text-amber-900" },
  { label: "练习", emoji: "📝", className: "border-emerald-200 bg-emerald-50 text-emerald-800" },
] as const;

export function LoginPage({ onSuccess }: { onSuccess: () => void }) {
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const r = await fetch("/api/login", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: user, password }),
      });
      if (r.status === 200) {
        markGateOpen();
        setError(null);
        onSuccess();
        return;
      }
      setError("账号或密码不对");
    } catch {
      setError("账号或密码不对");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="relative flex min-h-[100dvh] items-center justify-center overflow-hidden bg-[#eef6ff] p-4">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0"
        style={{
          backgroundImage:
            "linear-gradient(#93c5fd 1px, transparent 1px), linear-gradient(90deg, #fde68a 1px, transparent 1px)",
          backgroundSize: "100% 1.75rem, 2.5rem 100%",
          backgroundPosition: "0 3.25rem, 2.25rem 0",
          opacity: 0.35,
        }}
      />
      <span
        aria-hidden
        className="pointer-events-none absolute right-8 top-16 text-2xl"
      >
        📐
      </span>
      <span
        aria-hidden
        className="pointer-events-none absolute bottom-10 left-8 text-2xl"
      >
        📗
      </span>
      <span
        aria-hidden
        className="pointer-events-none absolute bottom-12 right-10 h-1.5 w-20 rounded-full bg-rose-400/80"
      />

      <div className="relative w-full max-w-sm">
        <div
          aria-hidden
          className="absolute inset-0 translate-x-2.5 translate-y-2.5 rotate-[3deg] rounded-2xl border border-amber-200 bg-amber-50"
        />
        <div
          aria-hidden
          className="absolute inset-0 -translate-x-2 -translate-y-2 -rotate-[3deg] rounded-2xl border border-sky-200 bg-sky-50"
        />
        <form
          onSubmit={onSubmit}
          className="relative space-y-3 rounded-2xl border border-slate-200 bg-white p-6 shadow-md"
        >
          <p className="text-xs font-medium text-sky-700">📚 试卷工作台</p>
          <h1 className="text-lg font-semibold text-slate-800">登录</h1>
          <p className="text-sm text-slate-600">拆题、出考点、生成练习</p>
          <ul className="flex flex-wrap gap-1.5">
            {CHIPS.map((chip) => (
              <li
                key={chip.label}
                className={`rounded-md border px-2 py-0.5 text-[11px] ${chip.className}`}
              >
                {chip.emoji} {chip.label}
              </li>
            ))}
          </ul>
          <label className="block text-sm text-slate-600">
            账号
            <input
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-slate-800 outline-none focus:border-sky-400"
              value={user}
              onChange={(e) => setUser(e.target.value)}
              autoComplete="username"
            />
          </label>
          <label className="block text-sm text-slate-600">
            密码
            <input
              type="password"
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-slate-800 outline-none focus:border-sky-400"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
            />
          </label>
          {error ? <p className="text-sm text-rose-600">{error}</p> : null}
          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-sky-700 px-3 py-2 text-sm font-medium text-white hover:bg-sky-800 disabled:opacity-60"
          >
            登录
          </button>
        </form>
      </div>
    </div>
  );
}