// The inventory: a big grid of tiles (art, count, rarity frame, a glow from T5), tabs by kind with counts, search, sort, and a
// detail card for the selected item. Keys: arrows move, / searches, 1-9 pick a tab, S sells (with a confirm).
import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import { get, LoggedOut } from "../api";
import { go } from "../router";
import type { Item } from "../types";
import { ItemIcon, SIZE } from "../ui/Icon";
import { Key, useKeys } from "../ui/keys";
import { glowPulse, popIn } from "../ui/motion";
import { ItemCard } from "./ItemCard";

interface Tab {
  id: string;
  label: string;
  test: (i: Item) => boolean;
}

// The tabs, in order. An item lands in the first tab whose test it passes ("All" is separate).
const TABS: Tab[] = [
  { id: "ores", label: "Ores", test: (i) => i.category === "material" && i.skill === "mining" },
  { id: "fish", label: "Fish", test: (i) => i.category === "fish" },
  { id: "wood", label: "Wood", test: (i) => i.category === "material" && i.skill === "foraging" },
  { id: "crops", label: "Crops", test: (i) => i.category === "crop" || i.category === "seed" },
  { id: "parts", label: "Parts", test: (i) => i.category === "part" },
  { id: "tools", label: "Tools", test: (i) => i.category === "tool" || i.category === "accessory" },
  { id: "scrolls", label: "Scrolls", test: (i) => i.category === "scroll" },
  { id: "food", label: "Bait & pet food", test: (i) => i.category === "bait" || i.category === "pet_food" },
  { id: "quest", label: "Quest", test: (i) => i.category === "quest_item" || i.category === "key_item" },
  { id: "other", label: "Other", test: () => true },
];

const tabOf = (i: Item) => TABS.find((t) => t.test(i))!.id;

const SORTS: Record<string, { label: string; cmp: (a: Item, b: Item) => number }> = {
  rarity: { label: "Rarity", cmp: (a, b) => b.rarity - a.rarity || a.name.localeCompare(b.name) },
  value: { label: "Value", cmp: (a, b) => b.value * (b.quantity ?? 1) - a.value * (a.quantity ?? 1) || a.name.localeCompare(b.name) },
  count: { label: "Most", cmp: (a, b) => (b.quantity ?? 0) - (a.quantity ?? 0) || a.name.localeCompare(b.name) },
  name: { label: "Name", cmp: (a, b) => a.name.localeCompare(b.name) },
};

export function Inventory({ selected, onWallet, onLoggedOut }: { selected: string | null; onWallet: () => void; onLoggedOut: () => void }) {
  const [items, setItems] = useState<Item[] | null>(null);
  const [search, setSearch] = useState("");
  const [tab, setTab] = useState("all");
  const [sort, setSort] = useState("rarity");
  const [error, setError] = useState<string | null>(null);
  const searchBox = useRef<HTMLInputElement>(null);
  const grid = useRef<HTMLDivElement>(null);

  const load = () =>
    get<{ items: Item[] }>("/inventory")
      .then((r) => setItems(r.items))
      .catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setError(e.message)));
  useEffect(() => { load(); }, []);

  const counts = useMemo(() => {
    const c: Record<string, number> = { all: items?.length ?? 0 };
    for (const i of items ?? []) c[tabOf(i)] = (c[tabOf(i)] ?? 0) + 1;
    return c;
  }, [items]);
  const tabs = [{ id: "all", label: "All" }, ...TABS.filter((t) => counts[t.id])];

  const shown = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (items ?? [])
      .filter((i) => (tab === "all" || tabOf(i) === tab) && (!q || i.name.toLowerCase().includes(q)))
      .sort(SORTS[sort].cmp);
  }, [items, tab, search, sort]);

  const index = Math.max(0, shown.findIndex((i) => i.id === selected));
  const current = shown.length ? shown[index] : null;
  const pick = (item: Item | undefined) => item && go("inventory", item.id, true);

  // Keep a selection: the first tile when nothing (or something now hidden) is selected.
  useEffect(() => {
    if (shown.length && !shown.some((i) => i.id === selected)) pick(shown[0]);
  }, [shown]);

  // Keep the selected tile on screen.
  useEffect(() => {
    grid.current?.querySelector(".tile.selected")?.scrollIntoView({ block: "nearest" });
  }, [selected]);

  // Tiles pop in once when the grid first fills.
  useEffect(() => {
    grid.current?.querySelectorAll(".tile").forEach((el, i) => i < 40 && popIn(el, i * 12));
  }, [items !== null, tab]);

  const columns = () => grid.current ? getComputedStyle(grid.current).gridTemplateColumns.split(" ").length : 1;
  const move = (step: number) => pick(shown[Math.min(shown.length - 1, Math.max(0, index + step))]);
  const [selling, setSelling] = useState(false);

  useKeys("Inventory", [
    { keys: ["arrowleft"], label: "Move the selection (arrow keys)", run: () => move(-1), repeat: true },
    { keys: ["arrowright"], label: "Move", run: () => move(1), repeat: true, hidden: true },
    { keys: ["arrowup"], label: "Move", run: () => move(-columns()), repeat: true, hidden: true },
    { keys: ["arrowdown"], label: "Move", run: () => move(columns()), repeat: true, hidden: true },
    { keys: ["/"], label: "Search", run: () => searchBox.current?.focus() },
    { keys: ["1", "2", "3", "4", "5", "6", "7", "8", "9"], label: "Pick a tab (1 = All)", run: (e) => {
      const t = tabs[Number(e.key) - 1];
      if (t) setTab(t.id);
    } },
    { keys: ["o"], label: "Change the sort", run: () => {
      const keys = Object.keys(SORTS);
      setSort(keys[(keys.indexOf(sort) + 1) % keys.length]);
    } },
    { keys: ["s"], label: "Sell the selected item", run: () => current && setSelling(true) },
  ]);

  if (error) return <div class="page-pad"><div class="card error-text">{error}</div></div>;
  if (!items) return <div class="page-pad"><div class="card muted">Opening your pack…</div></div>;

  return (
    <div class="inventory page-pad">
      <div class="inv-main">
        <div class="inv-head">
          <h1 class="display">Inventory</h1>
          <div class="row">
            <label class="search">
              <span aria-hidden="true">🔍</span>
              <input ref={searchBox} placeholder="Search" value={search} onInput={(e) => setSearch(e.currentTarget.value)}
                onKeyDown={(e) => {
                  // Esc / Enter leave the box (back to arrow keys) instead of leaving the page.
                  if (e.key === "Escape" || e.key === "Enter") { e.stopPropagation(); e.currentTarget.blur(); }
                }} />
              <Key k="/" />
            </label>
            <label class="sort">
              Sort <Key k="o" />
              <select value={sort} onChange={(e) => setSort(e.currentTarget.value)}>
                {Object.entries(SORTS).map(([id, s]) => <option value={id}>{s.label}</option>)}
              </select>
            </label>
          </div>
        </div>
        <div class="tabs-row inv-tabs">
          {tabs.map((t, n) => (
            <button class={`tab ${tab === t.id ? "active" : ""}`} onClick={() => setTab(t.id)}>
              {t.label} <span class="count">{counts[t.id]}</span> {n < 9 && <Key k={String(n + 1)} />}
            </button>
          ))}
        </div>
        {shown.length === 0 ? (
          <p class="muted empty">{items.length === 0 ? "Your pack is empty. Go dig something up!" : "Nothing matches."}</p>
        ) : (
          <div class="tile-grid" ref={grid} role="listbox" aria-label="Your items">
            {shown.map((item) => <Tile item={item} selected={item.id === current?.id} onClick={() => pick(item)} />)}
          </div>
        )}
      </div>
      {current && (
        <ItemCard key={current.id} id={current.id} selling={selling} onSelling={setSelling}
          onSold={(left) => {
            setItems((list) => (list ?? []).flatMap((i) => i.id !== current.id ? [i] : left > 0 ? [{ ...i, quantity: left }] : []));
            onWallet(); // the top bar's bits
          }}
          onLoggedOut={onLoggedOut} />
      )}
    </div>
  );
}

function Tile({ item, selected, onClick }: { item: Item; selected: boolean; onClick: () => void }) {
  const ref = useRef<HTMLButtonElement>(null);
  useEffect(() => (item.rarity >= 5 ? glowPulse(ref.current) : undefined), [item.rarity]);
  return (
    <button ref={ref} class={`tile tier-${item.rarity} ${item.rarity >= 5 ? "glow" : ""} ${selected ? "selected" : ""}`}
      onClick={onClick} role="option" aria-selected={selected} title={`${item.name} (T${item.rarity})`}>
      <ItemIcon item={item} size={SIZE.tile} />
      <span class="tile-qty num">{(item.quantity ?? 0).toLocaleString()}</span>
      <span class="tile-tier">T{item.rarity}</span>
      <span class="tile-name">{item.name}</span>
    </button>
  );
}
