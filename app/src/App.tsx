// The app shell: log-in gate, top bar, the island (always there, underneath), whatever page is open over it (fading in and out),
// the chat drawer and the key sheet. The island is home: every other page is a panel over it, and Esc goes back to it.
// Pages live in pages/; real-time scenes in scenes/. Global keys: M sea map, I inventory, Esc back, Tab chat, ? keys.
import { useEffect, useRef, useState } from "preact/hooks";
import { API_VERSION, get, GameError, LoggedOut, post, savedToken, saveToken } from "./api";
import { Feed } from "./Feed";
import { Login } from "./Login";
import { DevPage } from "./pages/Dev";
import { MapEditor } from "./pages/MapEditor";
import { World } from "./pages/World";
import { Fishing } from "./pages/Fishing";
import { Inventory } from "./pages/Inventory";
import { SeaMap } from "./pages/Map";
import { Mine } from "./pages/Mine";
import { SettingsPage } from "./pages/Settings";
import { go, type Page, useRoute } from "./router";
import { updateSettings, useSettings } from "./settings";
import { applyFonts } from "./theme/fonts";
import type { Me } from "./types";
import { TopBar } from "./TopBar";
import { KeySheet, useKeys } from "./ui/keys";

export function App() {
  const s = useSettings();
  const [token, setToken] = useState(savedToken());
  const [me, setMe] = useState<Me | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [devServer, setDevServer] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const [keySheet, setKeySheet] = useState(false);
  const route = useRoute();
  // the page over the island stays a moment after it closes, so it can fade out
  const [over, setOver] = useState<{ page: Page; arg: string | null } | null>(route.page === "world" ? null : route);
  const [closing, setClosing] = useState(false);
  const closeTimer = useRef(0);

  useEffect(() => applyFonts(s.fonts), [s.fonts]);
  useEffect(() => { document.documentElement.classList.toggle("low-effects", s.lowEffects); }, [s.lowEffects]);

  // Is the server up and speaking our version? (Again whenever the server URL changes.)
  useEffect(() => {
    get<{ ok: boolean; api_version: number }>("/health")
      .then((h) => { setDevServer(!!(h as { dev?: boolean }).dev); return h; })
      .then((h) => setProblem(h.api_version === API_VERSION ? null : "This app is out of date. Grab the newest version."))
      .catch((e) => setProblem(e instanceof GameError ? e.message : String(e)));
  }, [s.apiUrl]);

  const refreshMe = () =>
    get<Me>("/me")
      .then(setMe)
      .catch((e) => {
        if (e instanceof LoggedOut) setToken(null);
      });

  useEffect(() => {
    if (token) refreshMe();
    else setMe(null);
  }, [token, s.apiUrl]);

  useEffect(() => {
    clearTimeout(closeTimer.current);
    if (route.page !== "world") { setOver(route); setClosing(false); return; }
    setClosing(true);
    closeTimer.current = window.setTimeout(() => { setOver(null); setClosing(false); }, 180);
  }, [route.page, route.arg]);

  const logOut = async () => {
    await post("/auth/logout").catch(() => {});
    saveToken(null);
    setToken(null);
  };
  const loggedOut = () => setToken(null);
  const toggleChat = () => { setChatOpen((o) => !o); setUnread(0); };

  useKeys("Everywhere", [
    { keys: ["m"], label: "Sea map", run: () => go(route.page === "map" ? "world" : "map") },
    { keys: ["i"], label: "Inventory", run: () => go(route.page === "inventory" ? "world" : "inventory") },
    { keys: ["tab"], label: "Chat", run: toggleChat, inInputs: true },
    { keys: ["escape"], label: "Back to the island", run: () => (route.page === "world" ? null : go("world")) },
    { keys: ["?"], label: "This key sheet", run: () => setKeySheet(true) },
    { keys: [","], label: "Settings", run: () => go("settings") },
    ...(me?.dev ? [{ keys: ["`"], label: "Dev tools", run: () => go("dev") }] : []),
  ], { active: !!token, global: true });

  if (!token) {
    return (
      <div class="shell center">
        {problem && <div class="banner error">{problem} <a href="#/settings" onClick={() => setToken(null)}>Server settings</a></div>}
        <Login dev={devServer} onLoggedIn={(t) => { saveToken(t); setToken(t); }} />
        <LoginServer />
      </div>
    );
  }

  return (
    <div class="shell">
      <TopBar me={me} route={route} chatOpen={chatOpen} unread={unread} onChat={toggleChat} onKeys={() => setKeySheet(true)} onLogOut={logOut} />
      {problem && <div class="banner error">{problem}</div>}
      <main class="body world-home">
        <World active={route.page === "world"} onBanked={refreshMe} onLoggedOut={loggedOut} />
        {over && (
          <div class={`page-over ${SCENES.includes(over.page) ? "scene" : ""} ${closing ? "fade-out" : "fade-in"}`} key={over.page}
            onClick={(e) => e.target === e.currentTarget && go("world")}>
            <div class="page-over-body">
              {over.page === "map" && <SeaMap onSailed={refreshMe} onLoggedOut={loggedOut} />}
              {over.page === "mine" && <Mine onBanked={refreshMe} onLoggedOut={loggedOut} />}
              {over.page === "fishing" && <Fishing onBanked={refreshMe} onLoggedOut={loggedOut} />}
              {over.page === "inventory" && <Inventory selected={over.arg} onWallet={refreshMe} onLoggedOut={loggedOut} />}
              {over.page === "settings" && <SettingsPage tab={over.arg} />}
              {over.page === "dev" && <DevPage me={me} onChanged={refreshMe} />}
              {over.page === "editor" && (me?.dev ? <MapEditor /> : <div class="page-pad"><div class="card muted">The Map Editor is a dev tool.</div></div>)}
            </div>
          </div>
        )}
      </main>
      <Feed me={me?.username ?? ""} open={chatOpen} onClose={() => setChatOpen(false)} onUnread={() => !chatOpen && setUnread((n) => n + 1)}
        onLoggedOut={loggedOut} />
      {keySheet && <KeySheet onClose={() => setKeySheet(false)} />}
    </div>
  );
}

/** Pages that are full scenes of their own: they cover the island entirely (the rest are panels you can see the island behind). */
const SCENES: Page[] = ["mine", "fishing", "editor"];

/** On the log-in page: change the server address (e.g. a friend's hosted server) before logging in. */
function LoginServer() {
  const s = useSettings();
  const [open, setOpen] = useState(false);
  if (!open) return <button class="ghost small" onClick={() => setOpen(true)}>Server: {s.apiUrl}</button>;
  return <ServerField onDone={() => setOpen(false)} />;
}

export function ServerField({ onDone }: { onDone?: () => void }) {
  const s = useSettings();
  const [url, setUrl] = useState(s.apiUrl);
  return (
    <form class="row" onSubmit={(e) => { e.preventDefault(); updateSettings({ apiUrl: url.trim() }); onDone?.(); }}>
      <input value={url} onInput={(e) => setUrl(e.currentTarget.value)} placeholder="http://127.0.0.1:8765" style={{ minWidth: "260px" }} />
      <button class="primary small">Save</button>
    </form>
  );
}
