// The inventory (a menu tab): a sidebar of built-in tabs (every item lives in exactly one, no "All"), search and sort above a grid of square tiles,
// and the selected item's card on the right. Quality stars are drawn on the art (never in names); T5 and up get a
// calm ring. Keys: arrows move, 1-9 pick a tab, / searches, S sells (with a confirm).
import { useEffect, useMemo, useState } from "preact/hooks";
import { apiUrl, get, LoggedOut } from "../api";
import { openSidebar, PageHead, usePaged } from "../Sidebar";
import { DetailPanel } from "../ui/DetailPanel";
import type { Item } from "../types";
import { Icon, ItemIcon, Stars } from "../ui/Icon";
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

const ROWS = 11; // rows per page: sized for the sidebar at 1280x800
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

  const paged = usePaged(shown, ROWS, active?.id + "|" + search); // (the sidebar never scrolls: a fixed number of rows a page)
  const current = shown.find((i) => i.id === selected) ?? null; // the detail panel is open on this one
  const pick = (item: Item) => openSidebar("inventory", item.id);
  const closeDetail = () => openSidebar("inventory", null);

  if (error) return <div class="page-pad"><div class="card error-text">{error}</div></div>;
  if (!items) return null; // (the first open only: a blink, no "loading" card)

  return (
    <div class="inv">
      <PageHead title="Bag" />
      <nav class="inv-rail" aria-label="Categories">
        {rail.map((c) => (
          <button class={`inv-rail-btn ${active?.id === c.id ? "on" : ""}`} onClick={() => setCat(c.id)} title={c.label}>
            <Icon art={c.art} size={24} />
          </button>
        ))}
      </nav>
      <label class="inv-search">
        <input placeholder="Search" value={search} onInput={(e) => setSearch(e.currentTarget.value)}
          onKeyDown={(e) => { if (e.key === "Escape" || e.key === "Enter") { e.stopPropagation(); e.currentTarget.blur(); } }} />
        <span class="muted small">{shown.length} {shown.length === 1 ? "item" : "items"}</span>
      </label>
      <div class="row-list" role="listbox" aria-label="Your items">
        <div class="list-row list-head muted small"><span /><span>Item</span><span>Tier</span><span>Have</span><span>Value</span></div>
        {shown.length === 0 && <p class="muted inv-empty">{items.length === 0 ? "Your pack is empty. Go find something!" : "Nothing matches."}</p>}
        {paged.items.map((item) => (
          <button class={`list-row tier-${item.rarity} ${item.id === current?.id ? "selected" : ""}`} onClick={() => pick(item)} role="option" aria-selected={item.id === current?.id}>
            {toolArt[item.id] ? <img class="art" src={toolArt[item.id]} width={28} height={28} alt="" draggable={false} /> : <ItemIcon item={item} size={28} bare />}
            <span class="list-name">{item.name}{item.stars ? <Stars n={item.stars} size={10} /> : null}</span>
            <span class="num">T{item.rarity}</span>
            <span class="num">{(item.quantity ?? 0).toLocaleString()}</span>
            <span class="num muted">{item.value ? item.value.toLocaleString() : "-"}</span>
          </button>
        ))}
      </div>
      {current && (
        <DetailPanel title="Item" onClose={closeDetail}>
          <ItemCard id={current.id} toolArt={toolArt[current.id]} selling={selling} onSelling={setSelling}
            onSold={(left) => {
              setItems((list) => (list ?? []).flatMap((i) => (i.id !== current.id ? [i] : left > 0 ? [{ ...i, quantity: left }] : [])));
              onWallet(); // the top bar's bits
            }}
            onLoggedOut={onLoggedOut} />
        </DetailPanel>
      )}
    </div>
  );
}
