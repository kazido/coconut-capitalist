import { useEffect, useState } from "preact/hooks";
import { API_VERSION, get, GameError, LoggedOut, post, savedToken, saveToken } from "./api";
import { Feed } from "./Feed";
import { Inventory } from "./Inventory";
import { Login } from "./Login";
import { Mine } from "./Mine";
import type { Me } from "./types";

type Page = "mine" | "inventory";

export function App() {
  const [token, setToken] = useState(savedToken());
  const [me, setMe] = useState<Me | null>(null);
  const [page, setPage] = useState<Page>("mine");
  const [problem, setProblem] = useState<string | null>(null);

  // Is the server up and speaking our version?
  useEffect(() => {
    get<{ ok: boolean; api_version: number }>("/health")
      .then((h) => setProblem(h.api_version === API_VERSION ? null : "This app is out of date. Grab the newest version."))
      .catch((e) => setProblem(e instanceof GameError ? e.message : String(e)));
  }, []);

  const refreshMe = () =>
    get<Me>("/me")
      .then(setMe)
      .catch((e) => {
        if (e instanceof LoggedOut) setToken(null);
      });

  useEffect(() => {
    if (token) refreshMe();
    else setMe(null);
  }, [token]);

  const logOut = async () => {
    await post("/auth/logout").catch(() => {});
    saveToken(null);
    setToken(null);
  };

  if (!token) {
    return (
      <div class="shell center">
        {problem && <div class="banner error">{problem}</div>}
        <Login onLoggedIn={(t) => { saveToken(t); setToken(t); }} />
      </div>
    );
  }

  return (
    <div class="shell">
      <header class="topbar">
        <div class="brand">🥥 Coconut Capitalist</div>
        <nav class="tabs">
          <button class={page === "mine" ? "tab active" : "tab"} onClick={() => setPage("mine")}>⛏️ Mine</button>
          <button class={page === "inventory" ? "tab active" : "tab"} onClick={() => setPage("inventory")}>🎒 Inventory</button>
        </nav>
        {me && (
          <div class="wallet">
            <span title="Bits">💸 {me.bits.toLocaleString()}</span>
            <span title="Mining level">⛏️ Lv {me.skills.find((s) => s.skill === "mining")?.level ?? 1}</span>
            <span class="who">{me.username}</span>
            <button class="ghost small" onClick={logOut}>Log out</button>
          </div>
        )}
      </header>
      {problem && <div class="banner error">{problem}</div>}
      <main class="body">
        <section class="page">
          {page === "mine" && <Mine onBanked={refreshMe} onLoggedOut={() => setToken(null)} />}
          {page === "inventory" && <Inventory onLoggedOut={() => setToken(null)} />}
        </section>
        <Feed me={me?.username ?? ""} onLoggedOut={() => setToken(null)} />
      </main>
    </div>
  );
}
