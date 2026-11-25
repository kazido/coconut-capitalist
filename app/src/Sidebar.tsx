// The sidebar: Tab slides it over the right edge of the game (it never shrinks or reflows the page, which stays mounted and live
// underneath). Tabs: Bag, Bestiary, Tools, Skills, Settings, Dev. The game keeps ALL its keys while it is open: the sidebar takes
// only Q/E (tabs), Tab/Esc (close) and the mouse (its pages run with their own keys off, see KeysOff in ui/keys).
import { useEffect, useRef, useState } from "preact/hooks";
import { Bestiary } from "./pages/Bestiary";
import { DevPage } from "./pages/Dev";
import { Inventory } from "./pages/Inventory";
import { SettingsPage } from "./pages/Settings";
import { SkillsPage } from "./pages/Skills";
import { Tools } from "./pages/Tools";
import type { Me } from "./types";
import { Icon } from "./ui/Icon";
import { KeysOff } from "./ui/keys";

export type Tab = "inventory" | "bestiary" | "tools" | "skills" | "settings" | "dev";
export const TABS: { tab: Tab; label: string; art: string[]; glyph: string }[] = [
  { tab: "inventory", label: "Bag", art: ["ui_bag"], glyph: "🎒" },
  { tab: "bestiary", label: "Bestiary", art: ["ui_skull"], glyph: "👾" },
  { tab: "tools", label: "Tools", art: ["ui_dig"], glyph: "🛠️" },
  { tab: "skills", label: "Skills", art: ["ui_skills"], glyph: "📈" },
  { tab: "settings", label: "Settings", art: ["ui_gear"], glyph: "⚙️" },
  { tab: "dev", label: "Dev", art: ["ui_bug"], glyph: "🛠️" },
];

interface State { open: boolean; tab: Tab; arg: string | null }
let state: State = { open: false, tab: "inventory", arg: null };
const listeners = new Set<() => void>();
const set = (next: Partial<State>) => { state = { ...state, ...next }; listeners.forEach((f) => f()); };

/** Open the sidebar on a tab (and, for the Bag, the item to select; for Settings, the sub-tab). */
export function openSidebar(tab: Tab = state.tab, arg: string | null = null): void { set({ open: true, tab, arg }); }
export function closeSidebar(): void { set({ open: false }); }
export function toggleSidebar(): void { set({ open: !state.open }); }
/** Open the Bestiary on one enemy (e.g. click a foe in a fight). */
export function openBestiary(enemyId: string): void { openSidebar("bestiary", enemyId); }
export function stepSidebarTab(d: number, dev: boolean): void {
  const tabs = TABS.filter((t) => t.tab !== "dev" || dev);
  const i = Math.max(0, tabs.findIndex((t) => t.tab === state.tab));
  set({ tab: tabs[(i + d + tabs.length) % tabs.length].tab, arg: null });
}
export function useSidebar(): State {
  const [, tick] = useState(0);
  useEffect(() => { const f = () => tick((n) => n + 1); listeners.add(f); return () => { listeners.delete(f); }; }, []);
  return state;
}

export function Sidebar({ me, onWallet, onLoggedOut, onChanged }: { me: Me | null; onWallet: () => void; onLoggedOut: () => void; onChanged: () => void }) {
  const side = useSidebar();
  // stays mounted a moment after closing so it can slide out
  const [shown, setShown] = useState(side.open);
  const timer = useRef(0);
  useEffect(() => {
    clearTimeout(timer.current);
    if (side.open) setShown(true);
    else timer.current = window.setTimeout(() => setShown(false), 160);
  }, [side.open]);
  if (!shown && !side.open) return null;
  const tabs = TABS.filter((t) => t.tab !== "dev" || me?.dev);
  const tab = tabs.some((t) => t.tab === side.tab) ? side.tab : "inventory";
  return (
    <aside class={`sidebar ${side.open ? "in" : "out"}`} aria-label="Menu">
      <nav class="sidebar-tabs" style={{ "--n": tabs.length }}>
        {tabs.map((t) => (
          <button class={`menu-tab ${tab === t.tab ? "on" : ""}`} onClick={() => openSidebar(t.tab)} title={t.label}>
            <Icon art={t.art} icon={{ url: null, text: t.glyph }} size={22} /> {t.label}
          </button>
        ))}
      </nav>
      <KeysOff.Provider value={true}>
        <div class="sidebar-content" key={tab}>
          {tab === "inventory" && <Inventory selected={side.arg} onWallet={onWallet} onLoggedOut={onLoggedOut} />}
          {tab === "bestiary" && <Bestiary want={side.arg} onLoggedOut={onLoggedOut} />}
          {tab === "tools" && <Tools onLoggedOut={onLoggedOut} />}
          {tab === "skills" && <SkillsPage me={me} />}
          {tab === "settings" && <SettingsPage tab={side.arg} />}
          {tab === "dev" && <DevPage me={me} onChanged={onChanged} />}
        </div>
      </KeysOff.Provider>
      <div class="sidebar-hint muted small">Q / E tabs · Tab or Esc closes</div>
    </aside>
  );
}
