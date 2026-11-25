// The Dev page: cheat buttons for testing on the dev account (give bits, items, tools, levels, sail anywhere) and a door to every
// skill scene. Only shown when the server runs in dev mode (APP_DEV=1, set by ./play) and you are logged in as the dev account;
// the server refuses every cheat otherwise (cococap/api/dev.py).
import { useEffect, useMemo, useState } from "preact/hooks";
import type { ComponentChildren } from "preact";
import { get, post } from "../api";
import { go } from "../router";
import { openSidebar } from "../Sidebar";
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

/** One expandable section; only one is open at a time, so the page stays short and the same size. */
function Section({ id, title, hint, open, onToggle, children }: { id: string; title: string; hint?: string; open: string; onToggle: (id: string) => void; children: ComponentChildren }) {
  const on = open === id;
  return (
    <section class={`dev-section ${on ? "open" : ""}`}>
      <button class="dev-head" onClick={() => onToggle(on ? "" : id)} aria-expanded={on}>
        <span class="dev-title">{title}</span>
        {hint && <span class="dev-hint muted">{hint}</span>}
        <span class="dev-chev">{on ? "▾" : "▸"}</span>
      </button>
      {on && <div class="dev-body">{children}</div>}
    </section>
  );
}

export function DevPage({ me, onChanged }: { me: Me | null; onChanged: () => void }) {
  const [cat, setCat] = useState<Catalog | null>(null);
  const [open, setOpen] = useState("items");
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

  const sec = { open, onToggle: setOpen };
  return (
    <div class="page-pad dev">
      <header class="dev-top">
        <h1 class="display">Dev</h1>
        <span class={`dev-note ${note?.bad ? "error-text" : "muted"}`}>{note?.text ?? "Cheats for the dev account"}</span>
      </header>
      <Section id="money" title="Money" {...sec}><Money run={run} me={me} /></Section>
      <Section id="items" title="Give item" {...sec}><Items cat={cat} run={run} /></Section>
      <Section id="tools" title="Give tool" {...sec}><Tools cat={cat} run={run} /></Section>
      <Section id="levels" title="Skill level" {...sec}><Levels cat={cat} run={run} me={me} /></Section>
      <Section id="areas" title="Go to area" hint={`Ship ${cat.ship.tier}/${cat.ship.max_tier}`} {...sec}><Areas cat={cat} run={run} me={me} /></Section>
      <Section id="scenes" title="Scenes" {...sec}><Scenes /></Section>
      <Section id="save" title="Save" {...sec}>
        <div class="dev-form cols-2">
          <button onClick={() => run("/dev/cooldowns", {}, "Cooldowns reset.")}>Reset cooldowns</button>
          <button onClick={() => confirm("Empty the dev bag? (Tools are kept.)") && run("/dev/clear-items", {}, "Bag emptied.")}>Empty bag</button>
        </div>
      </Section>
    </div>
  );
}

type Run = (path: string, body: unknown, done: string) => void;

function Money({ run, me }: { run: Run; me: Me }) {
  const [currency, setCurrency] = useState("bits");
  const have = { bits: me.bits, tokens: me.tokens, luckbucks: me.luckbucks }[currency] ?? 0;
  const amounts = currency === "bits" ? [1_000, 100_000, 10_000_000] : [1, 10, 100];
  return (
    <>
      <div class="dev-form cols-2">
        <select value={currency} onChange={(e) => setCurrency(e.currentTarget.value)}>
          <option value="bits">Bits</option>
          <option value="tokens">Tokens</option>
          <option value="luckbucks">Luckbucks</option>
        </select>
        <div class="dev-readout">Have <b class="num">{have.toLocaleString()}</b></div>
      </div>
      <div class="dev-form cols-4">
        {amounts.map((n) => (
          <button onClick={() => run("/dev/money", { currency, amount: n }, `+${n.toLocaleString()} ${currency}.`)}>+{n.toLocaleString()}</button>
        ))}
        <button onClick={() => run("/dev/money", { currency, amount: -have }, `${currency} set to 0.`)}>Zero</button>
      </div>
    </>
  );
}

function Items({ cat, run }: { cat: Catalog; run: Run }) {
  const kinds = useMemo(() => [...new Set(cat.items.map((i) => i.category))].sort(), [cat.items]);
  const [kind, setKind] = useState(kinds[0] ?? "");
  const choices = useMemo(() => cat.items.filter((i) => i.category === kind).sort((a, b) => a.rarity - b.rarity || a.name.localeCompare(b.name)), [cat.items, kind]);
  const [id, setId] = useState("");
  const [qty, setQty] = useState(10);
  const item = choices.find((i) => i.id === id) ?? choices[0];
  return (
    <>
      <div class="dev-form cols-2">
        <select value={kind} aria-label="Kind" onChange={(e) => { setKind(e.currentTarget.value); setId(""); }}>
          {kinds.map((k) => <option value={k}>{k.replace("_", " ")}</option>)}
        </select>
        <select value={item?.id ?? ""} aria-label="Item" onChange={(e) => setId(e.currentTarget.value)}>
          {choices.map((i) => <option value={i.id}>{i.name} (T{i.rarity})</option>)}
        </select>
        <input type="number" value={qty} min={-1000000} max={1000000} aria-label="Quantity" onInput={(e) => setQty(Number(e.currentTarget.value) || 1)} />
        <button class="primary" disabled={!item}
          onClick={() => item && run("/dev/item", { item_id: item.id, quantity: qty }, `${qty > 0 ? "+" : ""}${qty} ${item.name}.`)}>
          {item && <Icon art={item.art} icon={item.icon} size={22} />} Give
        </button>
      </div>
      <p class="dev-foot muted small">A negative quantity takes items away.</p>
    </>
  );
}

function Tools({ cat, run }: { cat: Catalog; run: Run }) {
  const [kind, setKind] = useState(cat.tool_kinds[0]);
  const [tier, setTier] = useState(1);
  const [trim, setTrim] = useState(1);
  const opts = Array.from({ length: cat.tool_tiers }, (_, i) => <option value={i + 1}>T{i + 1}</option>);
  return (
    <div class="dev-form cols-4">
      <select value={kind} onChange={(e) => setKind(e.currentTarget.value)}>
        {cat.tool_kinds.map((k) => <option value={k}>{k}</option>)}
      </select>
      <select value={tier} title="Head part tier" onChange={(e) => setTier(Number(e.currentTarget.value))}>{opts}</select>
      <select value={trim} title="Handle part tier" onChange={(e) => setTrim(Number(e.currentTarget.value))}>{opts}</select>
      <button class="primary" onClick={() => run("/dev/tool", { kind, tier, trim_tier: trim, equip: true }, `${tier}/${trim} ${kind} made and equipped.`)}>Make + equip</button>
    </div>
  );
}

function Levels({ cat, run, me }: { cat: Catalog; run: Run; me: Me }) {
  const [skill, setSkill] = useState("all");
  const [level, setLevel] = useState(10);
  const now = skill === "all" ? null : me.skills.find((s) => s.skill === skill)?.level ?? 1;
  return (
    <>
      <div class="dev-form cols-3">
        <select value={skill} onChange={(e) => setSkill(e.currentTarget.value)}>
          <option value="all">All skills</option>
          {cat.skills.map((s) => <option value={s}>{skillInfo(s).glyph} {skillInfo(s).name}</option>)}
        </select>
        <input type="number" value={level} min={1} max={cat.max_level} aria-label="Level"
          onInput={(e) => setLevel(Math.min(cat.max_level, Math.max(1, Number(e.currentTarget.value) || 1)))} />
        <button class="primary" onClick={() => run("/dev/level", { skill, level }, `${skill === "all" ? "All skills" : skillInfo(skill).name} set to level ${level}.`)}>Set</button>
      </div>
      <div class="dev-form cols-5">
        {[1, 10, 25, 50, cat.max_level].map((n) => (
          <button onClick={() => run("/dev/level", { skill, level: n }, `Level ${n}.`)}>{n}</button>
        ))}
      </div>
      {now !== null && <p class="dev-foot muted small">Now level {now}.</p>}
    </>
  );
}

function Areas({ cat, run, me }: { cat: Catalog; run: Run; me: Me }) {
  return (
    <>
      <div class="dev-form cols-2">
        {cat.areas.map((a) => (
          <button class={a.id === me.area.id ? "on" : ""} onClick={() => run("/dev/area", { area_id: a.id }, `Now in ${a.name}.`)}>
            <Icon art={a.art} icon={a.icon} size={24} /> {a.name}
          </button>
        ))}
      </div>
      <p class="dev-foot muted small">Jumping maxes the ship and marks every area reached.</p>
    </>
  );
}

/** A door to every scene the app has, wherever you are (the scene itself still says if its gate is closed). */
function Scenes() {
  const scenes = Object.values(SKILLS).filter((s) => s.page);
  return (
    <div class="dev-form cols-3">
      {scenes.map((s) => (
        <button onClick={() => go(s.page!)}><Icon art={s.art} icon={{ url: null, text: s.glyph }} size={22} /> {s.name}</button>
      ))}
      <button onClick={() => openSidebar("inventory")}><Icon art={["ui_bag"]} size={24} /> Inventory</button>
      <button onClick={() => go("editor")}><Icon art={["ui_world"]} size={24} /> Map Editor</button>
      <button onClick={() => go("scene")} title="The painted island scene (retired as the home screen)"><Icon art={["ui_wave"]} size={24} /> Island scene</button>
    </div>
  );
}
