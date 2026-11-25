// The sidebar: Tab slides it over the right edge of the game (it never shrinks or reflows the page, which stays mounted and live
// underneath). Tabs: Bag, Bestiary, Tools, Skills, Settings, Dev. The game keeps ALL its keys while it is open: the sidebar takes
// only Q/E (tabs), Tab/Esc (close) and the mouse (paging too: no page keys) (its pages run with their own keys off, see KeysOff in ui/keys).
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
// Paging: the sidebar never scrolls. A tab that has more than fits calls `usePaged`; `PageHead` shows the page count with prev/next buttons (mouse only).
let pager = { page: 0, pages: 1 };
const pagerListeners = new Set<() => void>();
const setPager = (next: Partial<typeof pager>) => { pager = { ...pager, ...next }; pagerListeners.forEach((f) => f()); };
export function stepPage(d: number): void { setPager({ page: Math.max(0, Math.min(pager.pages - 1, pager.page + d)) }); }
function usePager() {
  const [, tick] = useState(0);
  useEffect(() => { const f = () => tick((n) => n + 1); pagerListeners.add(f); return () => { pagerListeners.delete(f); }; }, []);
  return pager;
}
/** The items on the current page (`perPage` at a time). `resetKey` jumps back to page 1 when it changes (a new filter). */
export function usePaged<T>(items: T[], perPage: number, resetKey: unknown = null): { items: T[]; page: number; pages: number; from: number } {
  const p = usePager();
  const pages = Math.max(1, Math.ceil(items.length / perPage));
  useEffect(() => { setPager({ pages }); return () => setPager({ page: 0, pages: 1 }); }, [pages]);
  const first = useRef(true);
  useEffect(() => { if (first.current) { first.current = false; return; } setPager({ page: 0 }); }, [resetKey]);
  const page = Math.min(p.page, pages - 1);
  return { items: items.slice(page * perPage, (page + 1) * perPage), page, pages, from: page * perPage };
}

/** For a list that fills its panel: the ref goes on the list box (a flex child that fills the space left, with a `.list-head` and `.list-row`s
 *  inside); `rows` is how many rows really fit, from the measured box and row height (so it follows font and layout changes). */
export function useFitRows(): [preact.RefObject<HTMLDivElement>, number] {
  const ref = useRef<HTMLDivElement>(null);
  const [rows, setRows] = useState(1);
  const calc = () => {
    const el = ref.current;
    if (!el) return;
    const row = el.querySelector(".list-row:not(.list-head)") as HTMLElement | null;
    const head = el.querySelector(".list-head") as HTMLElement | null;
    const h = row?.getBoundingClientRect().height || 36;
    setRows(Math.max(1, Math.floor((el.clientHeight - (head?.getBoundingClientRect().height ?? 0)) / h)));
  };
  useEffect(() => { // (every render: cheap, and picks up the first real row after the list loads)
    calc();
  });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(calc);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, rows];
}

/** The top row of every tab: its title on the left, the page count and prev/next on the right (mouse only). */
export function PageHead({ title }: { title: string }) {
  const pg = usePager();
  return (
    <div class="page-head">
      <h1 class="display">{title}</h1>
      <div class="pager">
        <button class="small" onClick={() => stepPage(-1)} disabled={pg.page === 0} aria-label="Previous page">‹</button>
        <span class="num small" title="Page">{pg.page + 1}/{pg.pages}</span>
        <button class="small" onClick={() => stepPage(1)} disabled={pg.page >= pg.pages - 1} aria-label="Next page">›</button>
      </div>
    </div>
  );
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
        <div class={`sidebar-content ${tab === "dev" ? "scrolls" : ""}`} key={tab}>
          {tab === "inventory" && <Inventory selected={side.arg} onWallet={onWallet} onLoggedOut={onLoggedOut} />}
          {tab === "bestiary" && <Bestiary want={side.arg} onLoggedOut={onLoggedOut} />}
          {tab === "tools" && <Tools onLoggedOut={onLoggedOut} />}
          {tab === "skills" && <SkillsPage me={me} />}
          {tab === "settings" && <SettingsPage tab={side.arg} />}
          {tab === "dev" && <DevPage me={me} onChanged={onChanged} />}
        </div>
      </KeysOff.Provider>
    </aside>
  );
}
