import { useState } from "preact/hooks";
import { post } from "./api";

export function Login({ onLoggedIn, dev }: { onLoggedIn: (token: string) => void; dev: boolean }) {
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: Event) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body = mode === "login" ? { username, password } : { username, password, code };
      const r = await post<{ token: string }>(mode === "login" ? "/auth/login" : "/auth/signup", body);
      onLoggedIn(r.token);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form class="card login" onSubmit={submit}>
      <h1>🥥 Coconut Capitalist</h1>
      <div class="segmented">
        <button type="button" class={mode === "login" ? "active" : ""} onClick={() => setMode("login")}>Log in</button>
        <button type="button" class={mode === "signup" ? "active" : ""} onClick={() => setMode("signup")}>Sign up</button>
      </div>
      <label>
        Username
        <input value={username} onInput={(e) => setUsername(e.currentTarget.value)} autoComplete="username" required />
      </label>
      <label>
        Password
        <input type="password" value={password} onInput={(e) => setPassword(e.currentTarget.value)}
          autoComplete={mode === "login" ? "current-password" : "new-password"} required />
      </label>
      {mode === "signup" && (
        <label>
          Code from <code>/applink</code> on Discord
          <input value={code} onInput={(e) => setCode(e.currentTarget.value)} placeholder="ABCD2345" autoComplete="off" required />
          <small>The code ties this account to your Discord save. Signing up again with a new code resets your log-in.</small>
        </label>
      )}
      {error && <div class="error-text">{error}</div>}
      <button class="primary" disabled={busy}>{mode === "login" ? "Log in" : "Create account"}</button>
      {dev && (
        // Dev server only (APP_DEV=1): one click into the dev save, where the Dev page's cheats work.
        <button type="button" class="ghost" disabled={busy}
          onClick={() => post<{ token: string }>("/dev/login").then((r) => onLoggedIn(r.token)).catch((err) => setError((err as Error).message))}>
          🛠️ Dev account
        </button>
      )}
      {dev && (
        // A brand-new save, wiped on every click: to try the game as a new player.
        <button type="button" class="ghost" disabled={busy}
          onClick={() => post<{ token: string }>("/dev/login?fresh=true").then((r) => onLoggedIn(r.token)).catch((err) => setError((err as Error).message))}>
          🌱 New player (fresh save)
        </button>
      )}
    </form>
  );
}
