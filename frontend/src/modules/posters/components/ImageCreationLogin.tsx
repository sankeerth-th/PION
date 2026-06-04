import type { FormEvent } from "react";
import { useState } from "react";

type Props = {
  onLogin: (username: string, password: string) => Promise<void>;
  error: string | null;
};

export function ImageCreationLogin({ onLogin, error }: Props) {
  const [username, setUsername] = useState("Sankeerth");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    try {
      await onLogin(username, password);
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="surface-card mx-auto w-full max-w-xl rounded-2xl p-5">
      <h2 className="text-xl font-semibold text-slate-950">Poster Studio Login</h2>
      <p className="mt-2 text-sm leading-6 text-slate-600">
        Image generation is protected. The OpenAI key stays on the backend and is never shown in the browser.
      </p>
      <form className="mt-5 grid gap-4" onSubmit={submit}>
        <label className="grid gap-1 text-sm">
          <span className="font-medium text-slate-700">Username</span>
          <input className="input" value={username} onChange={(event) => setUsername(event.target.value)} autoComplete="username" />
        </label>
        <label className="grid gap-1 text-sm">
          <span className="font-medium text-slate-700">Password</span>
          <input
            className="input"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
          />
        </label>
        {error && <div className="rounded-2xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}
        <button type="submit" className="btn-primary" disabled={loading}>
          {loading ? "Signing in..." : "Sign in"}
        </button>
      </form>
    </section>
  );
}
