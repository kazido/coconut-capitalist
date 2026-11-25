// The inventory (a menu tab): a slim rail of categories on the left, a roomy grid of small item cards in the middle, the selected
// item's card on the right. Search and sort sit above the grid. Quality stars are drawn on the art (never in names); T5 and up get a
// calm ring. Keys: arrows move, 1-9 pick a category, / searches, O changes the sort, S sells (with a confirm).
import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import { get, LoggedOut } from "../api";
import { go } from "../router";
import type { Item } from "../types";
import { Icon, ItemIcon } from "../ui/Icon";
import { Key, useKeys } from "../ui/keys";
import { ItemCard } from "./ItemCard";

interface Category {
  id: string;
  label: string;
  art: string[];
  glyph: string;
  test: (i: Item) => boolean;
}

// The categories, in order. An item lands in the first whose test it passes ("All" is separate).
const CATEGORIES: Category[] = [
  { id: "ores", label: "Ores", art: ["ui_skill_mining"], glyph: "⛏️", test: (i) => i.category === "material" && i.skill === "mining" },
  { id: "fish", label: "Fish", art: ["ui_skill_fishing"], glyph: "🐟", test: (i) => i.category === "fish" },
  { id: "wood", label: "Wood", art: ["ui_skill_foraging"], glyph: "🪵", test: (i) => i.category === "material" && i.skill === "foraging" },
  { id: "crops", label: "Crops", art: ["ui_skill_farming"], glyph: "🌾", test: (i) => i.category === "crop" || i.category === "seed" },
  { id: "parts", label: "Parts", art: ["ui_box"], glyph: "🔩", test: (i) => i.category === "part" },
  { id: "tools", label: "Tools", art: ["ui_dig"], glyph: "🛠️", test: (i) => i.category === "tool" || i.category === "accessory" },
  { id: "scrolls", label: "Scrolls", art: [], glyph: "📜", test: (i) => i.category === "scroll" },
  { id: "food", label: "Bait & food", art: ["ui_paw"], glyph: "🪱", test: (i) => i.category === "bait" || i.category === "pet_food" },
  { id: "quest", label: "Quest", art: ["ui_quest"], glyph: "📌", test: (i) => i.category === "quest_item" || i.category === "key_item" },
  { id: "other", label: "Other", art: ["ui_crate"], glyph: "📦", test: () => true },
];
const ALL: Omit<Category, "test"> = { id: "all", label: "All", art: ["ui_bag"], glyph: "🎒" };
const categoryOf = (i: Item) => CATEGORIES.find((c) => c.test(i))!.id;

const SORTS: { id: string; label: string; cmp: (a: Item, b: Item) => number }[] = [
  { id: "rarity", label: "Rarity", cmp: (a, b) => b.rarity - a.rarity || b.stars - a.stars || a.name.localeCompare(b.name) },
  { id: "value", label: "Value", cmp: (a, b) => b.value * (b.quantity ?? 1) - a.value * (a.quantity ?? 1) || a.name.localeCompare(b.name) },
  { id: "count", label: "Most", cmp: (a, b) => (b.quantity ?? 0) - (a.quantity ?? 0) || a.name.localeCompare(b.name) },
  { id: "name", label: "A–Z", cmp: (a, b) => a.name.localeCompare(b.name) || b.stars - a.stars },
];

let lastItems: Item[] | null = null; // shown at once when the tab opens again (then refreshed), so it never flashes "loading"

export function Inventory({ selected, onWallet, onLoggedOut }: { selected: string | null; onWallet: () => void; onLoggedOut: () => void }) {
  const [items, setItemsState] = useState<Item[] | null>(lastItems);
  const setItems = (fn: (l: Item[] | null) => Item[]) => setItemsState((l) => (lastItems = fn(l)));
  const [search, setSearch] = useState("");
  const [cat, setCat] = useState("all");
  const [sort, setSort] = useState("rarity");
  const [error, setError] = useState<string | null>(null);
  const [selling, setSelling] = useState(false);
  const searchBox = useRef<HTMLInputElement>(null);
  const grid = useRef<HTMLDivElement>(null);

  useEffect(() => {
    get<{ items: Item[] }>("/inventory")
      .then((r) => setItems(() => r.items))
      .catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setError(e.message)));
  }, []);

  const counts = useMemo(() => {
    const c: Record<string, number> = { all: items?.length ?? 0 };
    for (const i of items ?? []) c[categoryOf(i)] = (c[categoryOf(i)] ?? 0) + 1;
    return c;
  }, [items]);
  const rail = [ALL, ...CATEGORIES.filter((c) => counts[c.id])];

  const shown = useMemo(() => {
    const q = search.trim().toLowerCase();
    const by = SORTS.find((s) => s.id === sort)!.cmp;
    return (items ?? []).filter((i) => (cat === "all" || categoryOf(i) === cat) && (!q || i.name.toLowerCase().includes(q))).sort(by);
  }, [items, cat, search, sort]);
  const worth = useMemo(() => shown.reduce((n, i) => n + i.value * (i.quantity ?? 0), 0), [shown]);

  const index = Math.max(0, shown.findIndex((i) => i.id === selected));
  const current = shown.length ? shown[index] : null;
  const pick = (item: Item | undefined) => item && go("inventory", item.id, true);

  // keep a selection: the first card when nothing (or something now hidden) is selected
  useEffect(() => { if (shown.length && !shown.some((i) => i.id === selected)) pick(shown[0]); }, [shown]);
  useEffect(() => { grid.current?.querySelector(".inv-item.selected")?.scrollIntoView({ block: "nearest" }); }, [selected]);

  const columns = () => (grid.current ? getComputedStyle(grid.current).gridTemplateColumns.split(" ").length : 1);
  const move = (step: number) => pick(shown[Math.min(shown.length - 1, Math.max(0, index + step))]);

  useKeys("Inventory", [
    { keys: ["arrowleft"], label: "Move the selection (arrow keys)", run: () => move(-1), repeat: true },
    { keys: ["arrowright"], label: "Move", run: () => move(1), repeat: true, hidden: true },
    { keys: ["arrowup"], label: "Move", run: () => move(-columns()), repeat: true, hidden: true },
    { keys: ["arrowdown"], label: "Move", run: () => move(columns()), repeat: true, hidden: true },
    { keys: ["1", "2", "3", "4", "5", "6", "7", "8", "9"], label: "Pick a category", run: (e) => { const c = rail[Number(e.key) - 1]; if (c) setCat(c.id); } },
    { keys: ["/"], label: "Search", run: () => searchBox.current?.focus() },
    { keys: ["o"], label: "Change the sort", run: () => setSort(SORTS[(SORTS.findIndex((s) => s.id === sort) + 1) % SORTS.length].id) },
    { keys: ["s"], label: "Sell the selected item", run: () => current && setSelling(true) },
  ]);

  if (error) return <div class="page-pad"><div class="card error-text">{error}</div></div>;
  if (!items) return <div class="page-pad" />; // (the first open only: a blink, no "loading" card)

  return (
    <div class="inv">
      <nav class="inv-rail" aria-label="Categories">
        {rail.map((c, n) => (
          <button class={`inv-rail-btn ${cat === c.id ? "on" : ""}`} onClick={() => setCat(c.id)} title={`${c.label} (${n + 1})`}>
            <Icon art={c.art} icon={{ url: null, text: c.glyph }} size={28} />
            <span class="inv-rail-label">{c.label}</span>
            <span class="inv-rail-count num">{counts[c.id]}</span>
          </button>
        ))}
      </nav>

      <section class="inv-main">
        <header class="inv-bar">
          <label class="inv-search">
            <input ref={searchBox} placeholder="Search your pack" value={search} onInput={(e) => setSearch(e.currentTarget.value)}
              onKeyDown={(e) => {
                // Esc / Enter leave the box (back to the arrow keys) instead of leaving the page
                if (e.key === "Escape" || e.key === "Enter") { e.stopPropagation(); e.currentTarget.blur(); }
              }} />
            <Key k="/" />
          </label>
          <div class="inv-sort" role="radiogroup" aria-label="Sort">
            {SORTS.map((s) => (
              <button class={`inv-sort-btn ${sort === s.id ? "on" : ""}`} role="radio" aria-checked={sort === s.id} onClick={() => setSort(s.id)}>{s.label}</button>
            ))}
            <Key k="o" />
          </div>
        </header>
        <div class="inv-summary muted small">
          {shown.length} {shown.length === 1 ? "item" : "items"} · worth <b class="num">{worth.toLocaleString()}</b> bits
        </div>
        {shown.length === 0 ? (
          <p class="muted inv-empty">{items.length === 0 ? "Your pack is empty. Go find something!" : "Nothing matches."}</p>
        ) : (
          <div class="inv-grid" ref={grid} role="listbox" aria-label="Your items">
            {shown.map((item) => (
              <button class={`inv-item tier-${item.rarity} ${item.rarity >= 5 ? "high" : ""} ${item.id === current?.id ? "selected" : ""}`}
                onClick={() => pick(item)} role="option" aria-selected={item.id === current?.id} title={`${item.name} (T${item.rarity})`}>
                <ItemIcon item={item} size={48} />
                <span class="inv-item-qty num">{(item.quantity ?? 0).toLocaleString()}</span>
                <span class="inv-item-name">{item.name}</span>
              </button>
            ))}
          </div>
        )}
      </section>

      {current && (
        <ItemCard id={current.id} selling={selling} onSelling={setSelling}
          onSold={(left) => {
            setItems((list) => (list ?? []).flatMap((i) => (i.id !== current.id ? [i] : left > 0 ? [{ ...i, quantity: left }] : [])));
            onWallet(); // the top bar's bits
          }}
          onLoggedOut={onLoggedOut} />
      )}
    </div>
  );
}
