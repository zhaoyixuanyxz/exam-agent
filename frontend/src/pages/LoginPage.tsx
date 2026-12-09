import { FormEvent, useState } from "react";

import { tryOpenGate } from "../auth/gate";

export function LoginPage({ onSuccess }: { onSuccess: () => void }) {
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (tryOpenGate(user, password)) {
      setError(null);
      onSuccess();
      return;
    }
    setError("账号或密码不对");
  };

  return (
    <div className="flex min-h-[100dvh] items-center justify-center bg-slate-100 p-4">
      <form
        onSubmit={onSubmit}
        className="w-full max-w-sm space-y-3 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <h1 className="text-lg font-semibold text-slate-800">登录</h1>
        <label className="block text-sm text-slate-600">
          账号
          <input
            className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-slate-800"
            value={user}
            onChange={(e) => setUser(e.target.value)}
            autoComplete="username"
          />
        </label>
        <label className="block text-sm text-slate-600">
          密码
          <input
            type="password"
            className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-slate-800"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
          />
        </label>
        {error ? <p className="text-sm text-rose-600">{error}</p> : null}
        <button
          type="submit"
          className="w-full rounded-lg bg-slate-800 px-3 py-2 text-sm font-medium text-white"
        >
          登录
        </button>
      </form>
    </div>
  );
}