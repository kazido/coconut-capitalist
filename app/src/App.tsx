// The app shell: log-in gate, top bar, the island (always there, underneath), whatever page is open over it (fading in and out),
// the chat drawer and the key sheet. The island is home: every other page is a panel over it, and Esc goes back to it.
// Most pages are tabs of the menu (Tab opens and closes it, Q/E switch tabs). Chat is docked beside the island; Enter types.
// Pages live in pages/; real-time scenes in scenes/. Global keys: Tab menu, Enter chat, Esc back, ? keys.
import { useEffect, useRef, useState } from "preact/hooks";
import { API_VERSION, get, GameError, LoggedOut, post, savedToken, saveToken } from "./api";
import { Feed } from "./Feed";
import { Login } from "./Login";
import { Location } from "./pages/Location";
import { DevPage } from "./pages/Dev";
import { MapEditor } from "./pages/MapEditor";
import { Island } from "./pages/Island";
import { World } from "./pages/World";
import { Fishing } from "./pages/Fishing";
import { Inventory } from "./pages/Inventory";
import { Tools } from "./pages/Tools";
import { SeaMap } from "./pages/Map";
import { Mine } from "./pages/Mine";
import { SettingsPage } from "./pages/Settings";
import { SkillsPage } from "./pages/Skills";
import { go, type Page, useRoute } from "./router";
import { updateSettings, useSettings } from "./settings";
import { applyFonts } from "./theme/fonts";
import type { Me } from "./types";
import { TopBar } from "./TopBar";
import { sfx } from "./sfx";
import { Icon } from "./ui/Icon";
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
    if (route.page !== "world") { if (!over) sfx("open"); setOver(route); setClosing(false); return; }
    if (over) sfx("close");
    setClosing(true);
    closeTimer.current = window.setTimeout(() => { setOver(null); setClosing(false); }, 180);
  }, [route.page, route.arg]);

  // The menu's open page lives in the URL hash, so a new session must start back on the island: otherwise
  // the last account's page (e.g. Dev) stays open and the next account can't reach its inventory.
  const startFresh = () => go("world", null, true);
  const logOut = async () => {
    await post("/auth/logout").catch(() => {});
    saveToken(null);
    startFresh();
    setToken(null);
  };
  const loggedOut = () => { startFresh(); setToken(null); };
  const openChat = () => { setChatOpen(true); setUnread(0); };
  // the menu: its tabs, the one it opens on (the last you used), and Tab / Q / E
  const tabs = MENU.filter((t) => t.page !== "dev" || me?.dev);
  const inMenu = tabs.some((t) => t.page === route.page);
  const lastTab = useRef<Page>("inventory");
  if (inMenu) lastTab.current = route.page;
  const stepTab = (d: number) => {
    const i = tabs.findIndex((t) => t.page === route.page);
    go(tabs[(i + d + tabs.length) % tabs.length].page, null, true);
  };

  useKeys("Everywhere", [
    { keys: ["tab"], label: "Menu (open / close)", run: () => (inMenu ? go("world") : go(lastTab.current)) }, // opens from any page: home is an area page now, not "world"
    { keys: ["enter"], label: "Chat: type a message", run: openChat },
    { keys: ["escape"], label: "Back to the island", run: () => (route.page === "world" || (route.page === "location" && route.arg === "slime_hill" && !s.devWorld) ? null : go("world")) },
    { keys: ["?"], label: "This key sheet", run: () => setKeySheet(true) },
  ], { active: !!token, global: true });
  useKeys("Menu", [
    { keys: ["q"], label: "Previous tab", run: () => stepTab(-1) },
    { keys: ["e"], label: "Next tab", run: () => stepTab(1) },
  ], { active: inMenu, global: true });

  if (!token) {
    return (
      <div class="shell center">
        {problem && <div class="banner error">{problem} <a href="#/settings" onClick={() => setToken(null)}>Server settings</a></div>}
        <Login dev={devServer} onLoggedIn={(t) => { startFresh(); saveToken(t); setToken(t); }} />
        <LoginServer />
      </div>
    );
  }

  return (
    <div class="shell">
      <TopBar me={me} unread={unread} onMenu={() => go(inMenu ? "world" : lastTab.current)} onChat={openChat} onKeys={() => setKeySheet(true)} onLogOut={logOut} />
      {problem && <div class="banner error">{problem}</div>}
      <main class="body world-home">
        <div class="world-home-scene">
          {/* the old top-down World is behind the devWorld setting; without it the pages are full panels with no island under them */}
          {s.devWorld && <World active={route.page === "world"} mouse={route.page !== "map" && tabs.some((t) => t.page === route.page)} onBanked={refreshMe} onLoggedOut={loggedOut} />}
        </div>
        <Feed me={me?.username ?? ""} docked={!SCENES.includes(route.page)} open={chatOpen} onOpen={openChat} onClose={() => setChatOpen(false)}
          onUnread={() => !chatOpen && route.page !== "world" && setUnread((n) => n + 1)} onLoggedOut={loggedOut} />
        {over && (
          <div class={`page-over ${SCENES.includes(over.page) ? "scene" : tabs.some((t) => t.page === over.page) ? "menu-drawer" : ""} ${closing ? "fade-out" : "fade-in"}`}
            key={tabs.some((t) => t.page === over.page) ? "menu" : over.page /* (the menu's frame stays put while its tabs change) */}
            onClick={(e) => e.target === e.currentTarget && go("world")}>
            <div class="page-over-body">
              {tabs.some((t) => t.page === over.page) && (
                <nav class="menu-tabs" style={{ "--n": tabs.length }}>
                  {tabs.map((t) => (
                    <button class={`menu-tab ${over.page === t.page ? "on" : ""}`} onClick={() => go(t.page, null, true)}>
                      <Icon art={t.art} icon={{ url: null, text: t.glyph }} size={22} /> {t.label}
                    </button>
                  ))}
                  {s.devWorld && <button class="small" onClick={() => go("world")} title="Close the menu" aria-label="Close the menu">✕</button>}
                </nav>
              )}
              <div class="page-content" key={over.page}>
              {over.page === "map" && <SeaMap onSailed={refreshMe} onLoggedOut={loggedOut} />}
              {over.page === "location" && over.arg && <Location id={over.arg} me={me} onBanked={refreshMe} onLoggedOut={loggedOut} />}
              {over.page === "mine" && <Mine onBanked={refreshMe} onLoggedOut={loggedOut} />}
              {over.page === "scene" && (me?.dev ? <div class="grid-test"><Island onBanked={refreshMe} onLoggedOut={loggedOut} /></div>
                : <div class="page-pad"><div class="card muted">The painted island scene is a dev test.</div></div>)}
              {over.page === "fishing" && <Fishing want={over.arg} onBanked={refreshMe} onLoggedOut={loggedOut} />}
              {over.page === "inventory" && <Inventory selected={over.arg} onWallet={refreshMe} onLoggedOut={loggedOut} />}
              {over.page === "tools" && <Tools onLoggedOut={loggedOut} />}
              {over.page === "skills" && <SkillsPage me={me} />}
              {over.page === "settings" && <SettingsPage tab={over.arg} />}
              {over.page === "dev" && <DevPage me={me} onChanged={refreshMe} />}
              {over.page === "editor" && (me?.dev ? <MapEditor /> : <div class="page-pad"><div class="card muted">The Map Editor is a dev tool.</div></div>)}
              </div>
            </div>
          </div>
        )}
      </main>
      {keySheet && <KeySheet onClose={() => setKeySheet(false)} />}
    </div>
  );
}

/** The menu's tabs, in order (Q/E step through them). Dev shows for the dev account only. */
const MENU: { page: Page; label: string; art: string[]; glyph: string }[] = [
  { page: "inventory", label: "Bag", art: ["ui_bag"], glyph: "🎒" },
  { page: "tools", label: "Tools", art: ["ui_dig"], glyph: "🛠️" },
  { page: "skills", label: "Skills", art: ["ui_skills"], glyph: "📈" },
  { page: "map", label: "Sea map", art: ["ui_world"], glyph: "🧭" },
  { page: "settings", label: "Settings", art: ["ui_gear"], glyph: "⚙️" },
  { page: "dev", label: "Dev", art: ["ui_bug"], glyph: "🛠️" },
];

/** Pages that are full scenes of their own: they cover the island entirely (the rest are panels you can see the island behind). */
const SCENES: Page[] = ["mine", "fishing", "editor", "scene", "location"];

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
