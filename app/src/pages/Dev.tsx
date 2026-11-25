// The Dev page: cheat buttons for testing on the dev account (give bits, items, tools, levels, sail anywhere) and a door to every
// skill scene. Only shown when the server runs in dev mode (APP_DEV=1, set by ./play) and you are logged in as the dev account;
// the server refuses every cheat otherwise (cococap/api/dev.py).
import { useEffect, useMemo, useState } from "preact/hooks";
import { get, post } from "../api";
import { go } from "../router";
import { SKILLS, skillInfo } from "../skills";
import type { Icon as IconData, Item, Me } from "../types";
import { Icon } from "../ui/Icon";

interface Catalog {
  items: Item[];
  tool_kinds: string[];
  tool_tiers: number;
  skills: string[];
  max_level: number;
  areas: { id: string; name: string; icon: IconData; art: string[] }[];
  ship: { tier: number; max_tier: number; current: number; highest: number };
}

export function DevPage({ me, onChanged }: { me: Me | null; onChanged: () => void }) {
  const [cat, setCat] = useState<Catalog | null>(null);
  const [note, setNote] = useState<{ text: string; bad?: boolean } | null>(null);

  const load = () => get<Catalog>("/dev/catalog").then(setCat).catch((e) => setNote({ text: e.message, bad: true }));
  useEffect(() => { load(); }, []);

  /** Run one cheat, then redraw the top bar (bits, levels, area) and say what happened. */
  const run = async (path: string, body: unknown, done: string) => {
    try {
      await post(path, body);
      setNote({ text: done });
      onChanged();
      load();
    } catch (e) {
      setNote({ text: (e as Error).message, bad: true });
    }
  };

  if (!me?.dev) return <div class="page-pad"><div class="card muted">Dev tools are only on for the dev account on a dev server.</div></div>;
  if (!cat) return <div class="page-pad"><div class="card muted">{note?.text ?? "Loading dev tools…"}</div></div>;

  return (
    <div class="page-pad dev">
      <div class="row spread">
        <h1 class="display">Dev</h1>
        {note && <span class={note.bad ? "error-text" : "muted"}>{note.text}</span>}
      </div>
      <div class="dev-grid">
        <Money run={run} me={me} />
        <Items cat={cat} run={run} />
        <Tools cat={cat} run={run} />
        <Levels cat={cat} run={run} me={me} />
        <Areas cat={cat} run={run} me={me} />
        <Scenes />
        <section class="card dev-card">
          <h3>Save</h3>
          <div class="row">
            <button class="small" onClick={() => run("/dev/cooldowns", {}, "Cooldowns reset.")}>Reset cooldowns</button>
            <button class="small" onClick={() => confirm("Empty the dev bag? (Tools are kept.)") && run("/dev/clear-items", {}, "Bag emptied.")}>
              Empty bag
            </button>
          </div>
        </section>
      </div>
    </div>
  );
}

type Run = (path: string, body: unknown, done: string) => void;

function Money({ run, me }: { run: Run; me: Me }) {
  const [currency, setCurrency] = useState("bits");
  const have = { bits: me.bits, tokens: me.tokens, luckbucks: me.luckbucks }[currency] ?? 0;
  const amounts = currency === "bits" ? [1_000, 100_000, 10_000_000] : [1, 10, 100];
  return (
    <section class="card dev-card">
      <h3>Money</h3>
      <div class="row">
        <select value={currency} onChange={(e) => setCurrency(e.currentTarget.value)}>
          <option value="bits">💸 Bits</option>
          <option value="tokens">🎟️ Tokens</option>
          <option value="luckbucks">🍀 Luckbucks</option>
        </select>
        <span class="muted small">have <b class="num">{have.toLocaleString()}</b></span>
      </div>
      <div class="row">
        {amounts.map((n) => (
          <button class="small" onClick={() => run("/dev/money", { currency, amount: n }, `+${n.toLocaleString()} ${currency}.`)}>+{n.toLocaleString()}</button>
        ))}
        <button class="small" onClick={() => run("/dev/money", { currency, amount: -have }, `${currency} set to 0.`)}>Zero</button>
      </div>
    </section>
  );
}

function Items({ cat, run }: { cat: Catalog; run: Run }) {
  const [query, setQuery] = useState("");
  const [qty, setQty] = useState(10);
  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return cat.items.filter((i) => !q || i.name.toLowerCase().includes(q) || i.id.includes(q) || i.category.includes(q));
  }, [cat.items, query]);
  return (
    <section class="card dev-card wide">
      <h3>Give item</h3>
      <div class="row">
        <input value={query} onInput={(e) => setQuery(e.currentTarget.value)} placeholder="Search name, id or category" style={{ flex: 1 }} />
        <label class="row small">Qty <input type="number" value={qty} min={-1000000} max={1000000} style={{ width: "90px" }}
          onInput={(e) => setQty(Number(e.currentTarget.value) || 1)} /></label>
      </div>
      <div class="dev-items">
        {shown.map((i) => (
          <button class="dev-item" title={`${i.id} (${i.category}, T${i.rarity})`}
            onClick={() => run("/dev/item", { item_id: i.id, quantity: qty }, `${qty > 0 ? "+" : ""}${qty} ${i.name}.`)}>
            <Icon art={i.art} icon={i.icon} size={32} /> <span>{i.name}</span>
          </button>
        ))}
        {shown.length === 0 && <span class="muted small">No items match.</span>}
      </div>
      <span class="muted small">{cat.items.length} items; showing {shown.length}. A negative quantity takes items away.</span>
    </section>
  );
}

function Tools({ cat, run }: { cat: Catalog; run: Run }) {
  const [kind, setKind] = useState(cat.tool_kinds[0]);
  const [tier, setTier] = useState(1);
  return (
    <section class="card dev-card">
      <h3>Give tool</h3>
      <div class="row">
        <select value={kind} onChange={(e) => setKind(e.currentTarget.value)}>
          {cat.tool_kinds.map((k) => <option value={k}>{k}</option>)}
        </select>
        <select value={tier} onChange={(e) => setTier(Number(e.currentTarget.value))}>
          {Array.from({ length: cat.tool_tiers }, (_, i) => <option value={i + 1}>T{i + 1}</option>)}
        </select>
        <button class="small primary" onClick={() => run("/dev/tool", { kind, tier, equip: true }, `T${tier} ${kind} made and equipped.`)}>
          Make + equip
        </button>
      </div>
    </section>
  );
}

function Levels({ cat, run, me }: { cat: Catalog; run: Run; me: Me }) {
  const [skill, setSkill] = useState("all");
  const [level, setLevel] = useState(10);
  const now = skill === "all" ? null : me.skills.find((s) => s.skill === skill)?.level ?? 1;
  return (
    <section class="card dev-card">
      <h3>Skill level</h3>
      <div class="row">
        <select value={skill} onChange={(e) => setSkill(e.currentTarget.value)}>
          <option value="all">All skills</option>
          {cat.skills.map((s) => <option value={s}>{skillInfo(s).glyph} {skillInfo(s).name}</option>)}
        </select>
        <input type="number" value={level} min={1} max={cat.max_level} style={{ width: "70px" }}
          onInput={(e) => setLevel(Math.min(cat.max_level, Math.max(1, Number(e.currentTarget.value) || 1)))} />
        <button class="small primary" onClick={() => run("/dev/level", { skill, level }, `${skill === "all" ? "All skills" : skillInfo(skill).name} set to level ${level}.`)}>
          Set
        </button>
      </div>
      <div class="row">
        {[1, 10, 25, 50, cat.max_level].map((n) => (
          <button class="small" onClick={() => run("/dev/level", { skill, level: n }, `Level ${n}.`)}>{n}</button>
        ))}
        {now !== null && <span class="muted small">now {now}</span>}
      </div>
    </section>
  );
}

function Areas({ cat, run, me }: { cat: Catalog; run: Run; me: Me }) {
  return (
    <section class="card dev-card">
      <h3>Go to area</h3>
      <span class="muted small">Ship tier {cat.ship.tier}/{cat.ship.max_tier}. Jumping maxes the ship and marks every area reached.</span>
      <div class="dev-areas">
        {cat.areas.map((a) => (
          <button class={`dev-item ${a.id === me.area.id ? "on" : ""}`} onClick={() => run("/dev/area", { area_id: a.id }, `Now in ${a.name}.`)}>
            <Icon art={a.art} icon={a.icon} size={28} /> <span>{a.name}</span>
          </button>
        ))}
      </div>
    </section>
  );
}

/** A door to every scene the app has, wherever you are (the scene itself still says if its gate is closed). */
function Scenes() {
  const scenes = Object.values(SKILLS).filter((s) => s.page);
  return (
    <section class="card dev-card">
      <h3>Scenes</h3>
      <div class="row">
        {scenes.map((s) => (
          <button class="small" onClick={() => go(s.page!)}><Icon art={s.art} icon={{ url: null, text: s.glyph }} size={22} /> {s.name}</button>
        ))}
        <button class="small" onClick={() => go("inventory")}>🎒 Inventory</button>
        <button class="small" onClick={() => go("editor")}>🗺️ Map Editor</button>
        <button class="small" onClick={() => go("scene")} title="The painted island scene (retired as the home screen)">🖼️ Island scene</button>
      </div>
    </section>
  );
}
