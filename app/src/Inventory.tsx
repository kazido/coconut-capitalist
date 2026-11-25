import { useEffect, useMemo, useState } from "preact/hooks";
import { get, LoggedOut } from "./api";
import { Icon } from "./Icon";
import type { Item } from "./types";

export function Inventory({ onLoggedOut }: { onLoggedOut: () => void }) {
  const [items, setItems] = useState<Item[] | null>(null);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("all");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    get<{ items: Item[] }>("/inventory")
      .then((r) => setItems(r.items))
      .catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setError(e.message)));
  }, []);

  const categories = useMemo(() => ["all", ...new Set((items ?? []).map((i) => i.category))], [items]);
  const shown = (items ?? []).filter(
    (i) => (category === "all" || i.category === category) && i.name.toLowerCase().includes(search.toLowerCase()),
  );

  if (error) return <div class="card error-text">{error}</div>;
  if (!items) return <div class="card muted">Opening your pack…</div>;

  return (
    <div class="card">
      <div class="row spread">
        <h2>🎒 Inventory</h2>
        <div class="row">
          <select value={category} onChange={(e) => setCategory(e.currentTarget.value)}>
            {categories.map((c) => <option value={c}>{c === "all" ? "Everything" : c.replace("_", " ")}</option>)}
          </select>
          <input placeholder="Search" value={search} onInput={(e) => setSearch(e.currentTarget.value)} />
        </div>
      </div>
      {shown.length === 0 ? (
        <p class="muted">{items.length === 0 ? "Your pack is empty. Go dig something up!" : "Nothing matches."}</p>
      ) : (
        <div class="grid">
          {shown.map((item) => (
            <div class={`slot rarity-${item.rarity}`} title={`${item.name} (${item.category})`}>
              <Icon icon={item.icon} size={36} />
              <span class="slot-qty">{item.quantity?.toLocaleString()}</span>
              <span class="slot-name">{item.name}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
