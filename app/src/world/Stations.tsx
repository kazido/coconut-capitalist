// The World's station panels: the farm sign, the workbench and the anvil (cococap/api/stations.py). Each opens over the world when
// you act on its tile, fades in and out, and closes on Esc. Every rule is the server's; these only show and send choices.
import { useEffect, useState } from "preact/hooks";
import { GameError, get, LoggedOut, post } from "../api";
import type { Item } from "../types";
import { Icon } from "../ui/Icon";
import { KeyButton, useKeys } from "../ui/keys";

type Stack = Item & { quantity: number };

export function StationPanel({ kind, leaving, onClose, onChanged, onLoggedOut }: {
  kind: string; leaving: boolean; onClose: () => void; onChanged: () => void; onLoggedOut: () => void;
}) {
  const [note, setNote] = useState<{ text: string; bad?: boolean } | null>(null);
  useKeys("Station", [{ keys: ["escape"], label: "Close", run: onClose }], { modal: true, active: !leaving });
  /** Run a request; say what went wrong in the panel (a broken rule) or log out. */
  const run = async <T,>(fn: () => Promise<T>, done?: (r: T) => string | null): Promise<T | null> => {
    try {
      const r = await fn();
      const text = done?.(r);
      setNote(text ? { text } : null);
      onChanged();
      return r;
    } catch (e) {
      if (e instanceof LoggedOut) onLoggedOut();
      else setNote({ text: (e as Error).message, bad: e instanceof GameError });
      return null;
    }
  };
  const title = { farm: "Your farm", bench: "Workbench", anvil: "Anvil" }[kind] ?? kind;
  return (
    <div class={`world-panel-wrap ${leaving ? "fade-out" : "fade-in"}`} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div class="world-panel card">
        <div class="row spread">
          <h2 class="display">{title}</h2>
          <KeyButton k="escape" class="small ghost" onClick={onClose}>Close</KeyButton>
        </div>
        {note && <div class={`world-panel-note fade-in ${note.bad ? "error-text" : ""}`}>{note.text}</div>}
        {kind === "farm" && <Farm run={run} />}
        {kind === "bench" && <Bench run={run} />}
        {kind === "anvil" && <Anvil run={run} />}
      </div>
    </div>
  );
}

type Run = <T>(fn: () => Promise<T>, done?: (r: T) => string | null) => Promise<T | null>;
const list = (items: { name: string; quantity: number }[]) => items.map((i) => `${i.name} ×${i.quantity}`).join(", ");

// ---- the farm --------------------------------------------------------------------------------------------------------------
interface Plot { number: number; unlocked: boolean; ready: boolean; watered: boolean; golden: boolean; cycle: number; needed: number; progress: number; seed: Item | null; crop: Item | null }
interface FarmView { plots: Plot[]; seeds: (Stack & { grows: boolean })[]; next_rain_in: number; deeds: number; deed: Item; has_can: boolean; gift?: Stack[] }

function Farm({ run }: { run: Run }) {
  const [farm, setFarm] = useState<FarmView | null>(null);
  const [seed, setSeed] = useState<string | null>(null);
  useEffect(() => {
    run(() => get<FarmView>("/farm"), (f) => (f.gift?.length ? `A gift of seeds to start: ${list(f.gift)}` : null)).then((f) => f && setFarm(f));
  }, []);
  const harvest = () => run(() => post<FarmView & { harvest: { items: Stack[]; xp: number } }>("/farm/harvest", { plot: null }),
    (r) => `Harvested ${list(r.harvest.items) || "nothing"} · +${r.harvest.xp} xp`).then((f) => f && setFarm(f));
  const water = () => run(() => post<FarmView & { watered: { plots: number; grew: number } }>("/farm/water"),
    (r) => (r.watered.plots ? `Watered ${r.watered.plots} plot(s); ${r.watered.grew} grew.` : "Nothing needs water this hour.")).then((f) => f && setFarm(f));
  useKeys("Farm", [
    { keys: ["h"], label: "Harvest everything ready", run: harvest },
    { keys: ["w"], label: "Water", run: water },
  ], { modal: true });
  if (!farm) return <p class="muted">Walking out to the field…</p>;
  const ready = farm.plots.some((p) => p.ready);
  const pick = farm.seeds.find((s) => s.id === seed && s.grows) ?? farm.seeds.find((s) => s.grows);
  const plant = (n: number) => pick && run(() => post<FarmView>("/farm/plant", { plot: n, seed: pick.id })).then((f) => f && setFarm(f));
  return (
    <>
      <div class="row">
        <KeyButton k="h" class="primary" disabled={!ready} onClick={harvest}>Harvest ready</KeyButton>
        <KeyButton k="w" disabled={!farm.has_can} onClick={water}>{farm.has_can ? "Water" : "No watering can"}</KeyButton>
        <span class="muted small">Next rain in {Math.ceil(farm.next_rain_in / 60)} min · crops grow a step every rain</span>
      </div>
      <div class="farm-plots">
        {farm.plots.map((p) => (
          <button class={`farm-plot ${p.ready ? "ready" : ""} ${!p.unlocked ? "locked" : ""} ${p.golden ? "golden" : ""}`}
            disabled={!p.unlocked || (!!p.seed && !p.ready) || (!p.seed && !pick)}
            onClick={() => (p.ready ? run(() => post<FarmView>("/farm/harvest", { plot: p.number })).then((f) => f && setFarm(f)) : plant(p.number))}
            title={!p.unlocked ? `Needs a ${farm.deed.name}` : p.seed ? `${p.crop?.name}: ${p.cycle}/${p.needed}` : pick ? `Plant ${pick.name}` : "No seeds"}>
            {p.crop ? <Icon art={p.crop.art} icon={p.crop.icon} size={40} /> : <span class="muted">{p.unlocked ? "+" : "🔒"}</span>}
            {p.seed && <div class="farm-bar"><div style={{ width: `${Math.round(p.progress * 100)}%` }} /></div>}
            <span class="small">{!p.unlocked ? "locked" : p.ready ? "ready!" : p.seed ? `${p.cycle}/${p.needed}${p.watered ? " 💧" : ""}` : "empty"}</span>
          </button>
        ))}
      </div>
      <h3>Seeds</h3>
      <div class="row">
        {farm.seeds.length === 0 && <span class="muted">No seeds. They drop from crops and the wilds.</span>}
        {farm.seeds.map((s) => (
          <button class={`small ${pick?.id === s.id ? "active-choice" : ""}`} disabled={!s.grows} onClick={() => setSeed(s.id)}
            title={s.grows ? `Plant ${s.name}` : "Needs a better field"}>
            <Icon art={s.art} icon={s.icon} size={22} /> {s.name} ×{s.quantity}
          </button>
        ))}
      </div>
      {farm.plots.some((p) => !p.unlocked) && (
        <p class="muted small">
          Locked plots open with a {farm.deed.name} (you have {farm.deeds}).{" "}
          {farm.deeds > 0 && <button class="small" onClick={() => {
            const n = farm.plots.find((p) => !p.unlocked)!.number;
            run(() => post<FarmView>("/farm/buy-plot", { plot: n }), () => `Plot ${n} is yours.`).then((f) => f && setFarm(f));
          }}>Use a deed</button>}
        </p>
      )}
    </>
  );
}

// ---- the workbench ---------------------------------------------------------------------------------------------------------
interface Recipe { id: string; name: string; output: Stack; bits: number; inputs: (Stack & { owned: number })[]; needs: string; can_make: number }

function Bench({ run }: { run: Run }) {
  const [recipes, setRecipes] = useState<Recipe[] | null>(null);
  useEffect(() => { run(() => get<{ recipes: Recipe[] }>("/bench")).then((b) => b && setRecipes(b.recipes)); }, []);
  if (!recipes) return <p class="muted">Clearing the bench…</p>;
  const craft = (r: Recipe, times: number) =>
    run(() => post<{ recipes: Recipe[]; made: Stack[] }>("/bench/craft", { recipe: r.id, times }), (b) => `Made ${list(b.made)}`)
      .then((b) => b && setRecipes(b.recipes));
  return (
    <div class="bench-list">
      {recipes.map((r) => (
        <div class={`bench-row ${r.can_make ? "" : "cant"}`}>
          <Icon art={r.output.art} icon={r.output.icon} size={40} />
          <div class="bench-info">
            <b>{r.name}{r.output.quantity > 1 ? ` ×${r.output.quantity}` : ""}</b>
            <div class="small muted">
              {r.inputs.map((i) => <span class={i.owned >= i.quantity ? "" : "error-text"}>{i.name} {i.owned}/{i.quantity} · </span>)}
              {r.bits > 0 && <span>{r.bits} bits</span>}
              {r.needs && <span class="error-text"> · needs {r.needs}</span>}
            </div>
          </div>
          <button class="small" disabled={!r.can_make} onClick={() => craft(r, 1)}>Make</button>
          {r.can_make > 1 && <button class="small ghost" onClick={() => craft(r, r.can_make)}>All ({r.can_make})</button>}
        </div>
      ))}
    </div>
  );
}

// ---- the anvil -------------------------------------------------------------------------------------------------------------
interface Part { id: number; slot: string; tier: number; art: string[]; label: string; restricted: boolean; traits: { id: string; name: string; effect: string }[] }
interface AnvilView { kinds: string[]; parts: Part[]; max_traits: number; level: number }
interface Made { name: string; quality: string | null; power: number; traits: string[] }

function Anvil({ run }: { run: Run }) {
  const [anvil, setAnvil] = useState<AnvilView | null>(null);
  const [kind, setKind] = useState("axe");
  const [base, setBase] = useState<number | null>(null);
  const [trim, setTrim] = useState<number | null>(null);
  const [picks, setPicks] = useState<Record<number, string>>({});
  useEffect(() => { run(() => get<AnvilView>("/anvil")).then((a) => a && setAnvil(a)); }, []);
  if (!anvil) return <p class="muted">Stoking the coals…</p>;
  const of = (slot: string) => anvil.parts.filter((p) => p.slot === slot);
  const smith = () => base && trim && run(() => post<AnvilView & { made: Made }>("/anvil/smith", { kind, base, trim, picks }),
    (r) => `Smithed a ${r.made.quality ?? ""} ${r.made.name} (power ${r.made.power})${r.made.traits.length ? ` with ${r.made.traits.join(", ")}` : ""}!`)
    .then((a) => { if (a) { setAnvil(a); setBase(null); setTrim(null); setPicks({}); } });
  const column = (slot: string, chosen: number | null, choose: (id: number) => void) => (
    <div class="anvil-col">
      <h3>{slot === "base" ? "Base part" : "Trim part"}</h3>
      {of(slot).length === 0 && <p class="muted small">None yet: parts drop from every skill.</p>}
      {of(slot).map((p) => (
        <div class={`anvil-part ${chosen === p.id ? "on" : ""}`} onClick={() => choose(p.id)}>
          <span class="row"><Icon art={p.art} size={48} title={p.label} /><b>{p.label}</b></span>
          {p.traits.map((t) => (
            <label class="small" title={t.effect}>
              <input type="radio" name={`trait-${p.id}`} checked={picks[p.id] === t.id} disabled={chosen !== p.id}
                onChange={() => setPicks({ ...picks, [p.id]: t.id })} /> {t.name}
            </label>
          ))}
        </div>
      ))}
    </div>
  );
  return (
    <>
      <div class="row">
        <span>Make a</span>
        {anvil.kinds.map((k) => <button class={`small ${kind === k ? "active-choice" : ""}`} onClick={() => setKind(k)}>{k}</button>)}
        <span class="muted small">Smithing level {anvil.level}: higher levels roll better quality.</span>
      </div>
      <div class="anvil-cols">
        {column("base", base, (id) => setBase(id))}
        {column("trim", trim, (id) => setTrim(id))}
      </div>
      <button class="primary" disabled={!base || !trim} onClick={smith}>Smith the {kind}</button>
      <p class="muted small">Both parts are used up. Pick one trait from each part to keep (or none).</p>
    </>
  );
}
