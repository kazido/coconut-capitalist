// The inventory (a menu tab): a sidebar of built-in tabs (every item lives in exactly one, no "All"), search and sort above a grid of square tiles,
// and the selected item's card on the right. Quality stars are drawn on the art (never in names); T5 and up get a
// calm ring. Keys: arrows move, 1-9 pick a tab, / searches, S sells (with a confirm).
import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import { apiUrl, get, LoggedOut } from "../api";
import { openSidebar, usePaged } from "../Sidebar";
import type { Item } from "../types";
import { Icon, ItemIcon, Stars } from "../ui/Icon";
import { Key, useKeys } from "../ui/keys";
import { ItemCard } from "./ItemCard";

interface Category {
  id: string;
  label: string;
  art: string[];
  test: (i: Item) => boolean;
}

// The categories, in order. An item lands in the first whose test it passes (there is no "All").
const CATEGORIES: Category[] = [
  { id: "ores", label: "Ores", art: ["ui_skill_mining"], test: (i) => i.category === "material" && i.skill === "mining" },
  { id: "fish", label: "Fish", art: ["ui_skill_fishing"], test: (i) => i.category === "fish" },
  { id: "wood", label: "Wood", art: ["ui_skill_foraging"], test: (i) => i.category === "material" && i.skill === "foraging" },
  { id: "crops", label: "Crops", art: ["ui_skill_farming"], test: (i) => i.category === "crop" || i.category === "seed" },
  { id: "parts", label: "Parts", art: ["ui_box"], test: (i) => i.category === "part" },
  { id: "tools", label: "Tools", art: ["ui_dig"], test: (i) => i.category === "tool" || i.category === "accessory" },
  { id: "scrolls", label: "Scrolls", art: ["ui_scroll"], test: (i) => i.category === "scroll" },
  { id: "food", label: "Bait & food", art: ["ui_paw"], test: (i) => i.category === "bait" || i.category === "pet_food" },
  { id: "quest", label: "Quest", art: ["ui_quest"], test: (i) => i.category === "quest_item" || i.category === "key_item" },
  { id: "other", label: "Other", art: ["ui_crate"], test: () => true },
];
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
  const [toolArt, setToolArt] = useState<Record<string, string>>({}); // item id -> its rendered tool picture
  const [search, setSearch] = useState("");
  const [cat, setCat] = useState("");
  const sort = "rarity"; // (the sort picker is off for now)
  const [error, setError] = useState<string | null>(null);
  const [selling, setSelling] = useState(false);
  const searchBox = useRef<HTMLInputElement>(null);
  const grid = useRef<HTMLDivElement>(null);

  useEffect(() => {
    get<{ items: Item[]; tools?: { id: string; art_url: string | null }[] }>("/inventory")
      .then((r) => {
        setItems(() => r.items);
        const art: Record<string, string> = {};
        for (const t of r.tools ?? []) if (t.art_url && !art[t.id]) art[t.id] = apiUrl() + t.art_url; // the strongest copy comes first
        setToolArt(art);
      })
      .catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setError(e.message)));
  }, []);

  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    for (const i of items ?? []) c[categoryOf(i)] = (c[categoryOf(i)] ?? 0) + 1;
    return c;
  }, [items]);
  const rail = CATEGORIES.filter((c) => counts[c.id]);
  const active = rail.find((c) => c.id === cat) ?? rail[0]; // the first tab until one is picked

  const shown = useMemo(() => {
    const q = search.trim().toLowerCase();
    const by = SORTS.find((s) => s.id === sort)!.cmp;
    return (items ?? []).filter((i) => categoryOf(i) === active?.id && (!q || i.name.toLowerCase().includes(q))).sort(by);
  }, [items, active?.id, search, sort]);
  const worth = useMemo(() => shown.reduce((n, i) => n + i.value * (i.quantity ?? 0), 0), [shown]);

  const paged = usePaged(shown, 12, active?.id + "|" + search); // (the sidebar never scrolls: 12 tiles a page)
  const index = Math.max(0, shown.findIndex((i) => i.id === selected));
  const current = shown.length ? shown[index] : null;
  const pick = (item: Item | undefined) => item && openSidebar("inventory", item.id);

  // keep a selection: the first card when nothing (or something now hidden) is selected
  useEffect(() => { if (paged.items.length && !paged.items.some((i) => i.id === selected)) pick(paged.items[0]); }, [shown, paged.page]);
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
    { keys: ["s"], label: "Sell the selected item", run: () => current && setSelling(true) },
  ]);

  if (error) return <div class="page-pad"><div class="card error-text">{error}</div></div>;
  if (!items) return null; // (the first open only: a blink, no "loading" card)

  return (
    <div class="inv">
      <nav class="inv-rail" aria-label="Categories">
        {rail.map((c) => (
          <button class={`inv-rail-btn ${active?.id === c.id ? "on" : ""}`} onClick={() => setCat(c.id)} title={c.label}>
            <Icon art={c.art} size={30} />
            <span class="inv-rail-label">{c.label}</span>
          </button>
        ))}
      </nav>

      <section class="inv-main">
        <header class="inv-bar">
          <label class="inv-search">
            <input ref={searchBox} placeholder="Search" value={search} onInput={(e) => setSearch(e.currentTarget.value)}
              onKeyDown={(e) => {
                // Esc / Enter leave the box (back to the arrow keys) instead of leaving the page
                if (e.key === "Escape" || e.key === "Enter") { e.stopPropagation(); e.currentTarget.blur(); }
              }} />
            <Key k="/" />
          </label>
        </header>
        <div class="inv-summary muted small">
          {shown.length} {shown.length === 1 ? "item" : "items"}<span class="inv-worth"> · worth <b class="num">{worth.toLocaleString()}</b> bits</span>
        </div>
        {shown.length === 0 ? (
          <p class="muted inv-empty">{items.length === 0 ? "Your pack is empty. Go find something!" : "Nothing matches."}</p>
        ) : (
          <div class="inv-grid" ref={grid} role="listbox" aria-label="Your items">
            {paged.items.map((item) => (
              <button class={`inv-item tier-${item.rarity} ${item.rarity >= 5 ? "high" : ""} ${item.id === current?.id ? "selected" : ""}`}
                onClick={() => pick(item)} role="option" aria-selected={item.id === current?.id} title={`${item.name} (T${item.rarity})`}>
                {toolArt[item.id] ? <img class="art" src={toolArt[item.id]} width={52} height={52} alt={item.name} draggable={false} /> : <ItemIcon item={item} size={52} bare />}
                <span class="inv-item-foot">
                  <span class="inv-item-stars">{item.stars ? <Stars n={item.stars} size={12} /> : null}</span>
                  <span class="inv-item-qty num">{(item.quantity ?? 0).toLocaleString()}</span>
                </span>
              </button>
            ))}
          </div>
        )}
      </section>

      {current && (
        <ItemCard id={current.id} toolArt={toolArt[current.id]} selling={selling} onSelling={setSelling}
          onSold={(left) => {
            setItems((list) => (list ?? []).flatMap((i) => (i.id !== current.id ? [i] : left > 0 ? [{ ...i, quantity: left }] : [])));
            onWallet(); // the top bar's bits
          }}
          onLoggedOut={onLoggedOut} />
      )}
    </div>
  );
}
