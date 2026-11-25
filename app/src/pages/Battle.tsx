// A tile battle (docs/plans/tile-combat.md, slice 1): a flat top-down 10x5 board, the speed-meter turn strip, a skill bar whose
// patterns show as tinted tiles, red tint on a foe's charged hit, and a short timing press for crits and blocks.
// The server owns everything (cococap/services/tactics.py): this sends plain choices (a tile, a skill, a facing, a press quality
// 0..1) and draws what comes back. Walk: arrows or a click on a lit tile. Pick a skill (1-4): its pattern follows the mouse, snapping to
// the nearest facing (or the tile you point at, for ranged blasts); click fires. Keys while aiming: arrows turn it (or nudge the aimed
// tile), Space / Enter fires, the skill's key or Esc drops it. Space with nothing picked waits; Backspace undoes the walk; Esc forfeits.
// Effects (pulse, floating numbers, hit flash, sliding) are skipped on Low effects (CSS).
import { useEffect, useRef, useState } from "preact/hooks";
import { post } from "../api";
import { sfx } from "../sfx";
import type { Icon as IconData } from "../types";
import { Icon } from "../ui/Icon";
import { Key, useKeys } from "../ui/keys";
import { landing } from "./StrikeBar";
import "../battle.css";

interface U { id: string; name: string; side: string; x: number; y: number; facing: string; hp: number; max_hp: number; shield: number; alive: boolean; art: string[]; icon: IconData; boss: boolean }
interface Sk { id: string; name: string; description: string; ready: boolean; cooldown: number; pattern: number[][]; move: number; power: number; shape: string; range: number; area: number[][]; through: boolean; chain: number; charged: boolean }
interface Ev { t: string; unit?: string; amount?: number; crit?: boolean; x?: number; y?: number; kind?: string; quality?: number }
interface Summary { outcome: string; xp: number; kills: number; bits: number; items: { name: string; quantity: number }[]; part: string | null }
interface View {
  board: { w: number; h: number }; outcome: string | null; units: U[]; order: string[]; your_turn: boolean; you: string; move: number;
  reachable: number[][]; skills: Sk[]; charges: { unit: string; yours: boolean; tiles: number[][] }[]; press: { kind: string } | null; events: Ev[]; summary: Summary | null;
}
interface Plan { dest: number[] | null; facing: string; sel: number | null; target: number[] | null }

const DIRS: Record<string, number[]> = { right: [1, 0], left: [-1, 0], down: [0, 1], up: [0, -1] };
const ARROWS: Record<string, string> = { arrowright: "right", arrowleft: "left", arrowdown: "down", arrowup: "up" };
const same = (a: number[], b: number[]) => a[0] === b[0] && a[1] === b[1];

/** The same rotation as the server's (tactics.rotate): forward = facing, side = a quarter turn clockwise. */
function rotate(pos: number[], facing: string, pattern: number[][]): number[][] {
  const [fx, fy] = DIRS[facing];
  return pattern.map(([a, b]) => [pos[0] + a * fx + b * -fy, pos[1] + a * fy + b * fx]);
}

const facingToward = (from: number[], to: number[]) => {
  const dx = to[0] - from[0], dy = to[1] - from[1];
  return Math.abs(dx) >= Math.abs(dy) ? (dx >= 0 ? "right" : "left") : dy > 0 ? "down" : "up";
};
const dist = (a: number[], b: number[]) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]);

/** The tiles a skill would hit from `from` (the same rules as the server's tactics.aim); `target` is the aimed tile for blasts. */
function aimTiles(s: Sk, from: number[], facing: string, target: number[] | null, view: View): { tiles: number[][]; ok: boolean; reach: number[][] } {
  const { w, h } = view.board;
  const inside = (t: number[]) => t[0] >= 0 && t[1] >= 0 && t[0] < w && t[1] < h;
  const occupied = (t: number[]) => view.units.some((u) => u.alive && u.x === t[0] && u.y === t[1]);
  if (s.shape === "ray") {
    const [dx, dy] = DIRS[facing];
    const tiles: number[][] = [];
    for (let i = 1; i <= s.range; i++) {
      const t = [from[0] + i * dx, from[1] + i * dy];
      if (!inside(t)) break;
      tiles.push(t);
      if (!s.through && occupied(t)) break;
    }
    return { tiles, ok: true, reach: [] };
  }
  if (s.shape === "target") {
    const reach: number[][] = [];
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (dist([x, y], from) >= 1 && dist([x, y], from) <= s.range) reach.push([x, y]);
    const ok = !!target && dist(target, from) >= 1 && dist(target, from) <= s.range;
    return { tiles: ok ? s.area.map(([a, b]) => [target![0] + a, target![1] + b]).filter(inside) : [], ok, reach };
  }
  let at = from;
  if (s.move) {
    const [dx, dy] = DIRS[facing];
    for (let i = 0; i < s.move; i++) {
      const n = [at[0] + dx, at[1] + dy];
      if (!inside(n) || view.units.some((u) => u.alive && u.id !== view.you && u.x === n[0] && u.y === n[1])) break;
      at = n;
    }
  }
  return { tiles: rotate(at, facing, s.pattern).filter(inside), ok: true, reach: [] };
}

export function Battle({ zone, onExit, onLoggedOut }: { zone: string; onExit: (banked: boolean) => void; onLoggedOut: () => void }) {
  const [view, setView] = useState<View | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [plan, setPlan] = useState<Plan>({ dest: null, facing: "right", sel: null, target: null });
  const [floats, setFloats] = useState<{ id: number; x: number; y: number; text: string; crit: boolean; foe: boolean }[]>([]);
  const [flash, setFlash] = useState<Record<string, number>>({});
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const nextId = useRef(1);

  const apply = (v: View) => {
    setError(null);
    setView(v);
    const me = v.units.find((u) => u.id === v.you);
    setPlan({ dest: null, facing: me?.facing ?? "right", sel: null, target: null });
    for (const e of v.events) {
      if (e.t === "hit") {
        const id = nextId.current++;
        const foe = v.units.find((u) => u.id === e.unit)?.side === "enemy";
        setFloats((f) => [...f, { id, x: e.x ?? 0, y: e.y ?? 0, text: String(e.amount), crit: !!e.crit, foe }]);
        setTimeout(() => setFloats((f) => f.filter((x) => x.id !== id)), 900);
        setFlash((f) => ({ ...f, [e.unit!]: id }));
        setTimeout(() => setFlash((f) => (f[e.unit!] === id ? { ...f, [e.unit!]: 0 } : f)), 260);
        sfx(e.crit ? "perfect" : "chop");
      } else if (e.t === "swing" && !v.events.some((x) => x.t === "hit" && x.unit !== e.unit)) sfx("miss");
    }
    if (v.summary) sfx(v.summary.outcome === "win" ? "loot" : "crash");
  };
  const inFlight = useRef(false); // (a double key press must not send two actions)
  const send = (path: string, body: unknown = {}) => {
    if (inFlight.current) return Promise.resolve();
    inFlight.current = true;
    setBusy(true);
    return post<View>(path, body).then(apply).catch((e) => {
      if (e?.constructor?.name === "LoggedOut") onLoggedOut();
      else setError(e.message);
    }).finally(() => { inFlight.current = false; setBusy(false); });
  };
  useEffect(() => { send("/tactics/start", { zone }); }, [zone]);

  const me = view?.units.find((u) => u.id === view.you);
  const reach = view?.reachable ?? [];
  const pos = plan.dest ?? (me ? [me.x, me.y] : [0, 0]);
  const canAct = !!view?.your_turn && !busy && !confirm;
  const skill = plan.sel != null ? view?.skills[plan.sel] : undefined;

  const aiming = skill?.shape === "target";
  const step = (dir: string) => {
    if (!canAct || !view) return;
    const [dx, dy] = DIRS[dir];
    if (skill) { // aiming: a ranged blast's tile moves one step; any other skill just turns
      if (aiming) {
        const t = plan.target ?? pos;
        const n = [t[0] + dx, t[1] + dy];
        if (n[0] >= 0 && n[1] >= 0 && n[0] < view.board.w && n[1] < view.board.h) setPlan({ ...plan, target: n, facing: dir });
      } else setPlan({ ...plan, facing: dir });
      return;
    }
    const nxt = [pos[0] + dx, pos[1] + dy];
    const ok = reach.some((t) => same(t, nxt));
    setPlan({ ...plan, facing: dir, dest: ok ? (me && same(nxt, [me.x, me.y]) ? null : nxt) : plan.dest });
  };
  const fire = (idx: number | null) => {
    if (!canAct || !view) return;
    const s = idx != null ? view.skills[idx] : null;
    if (idx != null && !s?.ready) return;
    if (s?.shape === "target" && !aimTiles(s, pos, plan.facing, plan.target, view).ok) return setError("Aim at a lit tile in range.");
    send("/tactics/act", { skill: s?.id ?? null, move: plan.dest, facing: plan.facing, target: s?.shape === "target" ? plan.target : null });
  };
  const pick = (i: number) => {
    if (!canAct || !view?.skills[i]) return;
    const s = view.skills[i];
    if (plan.sel === i) return setPlan({ ...plan, sel: null });
    if (!s.ready) return;
    // a blast starts aimed at the nearest foe in range, so Space alone is a sensible shot
    const foes = view.units.filter((u) => u.alive && u.side === "enemy" && dist([u.x, u.y], pos) <= s.range).sort((a, b) => dist([a.x, a.y], pos) - dist([b.x, b.y], pos));
    setPlan({ ...plan, sel: i, target: s.shape === "target" ? (foes[0] ? [foes[0].x, foes[0].y] : [pos[0] + 2 * DIRS[plan.facing][0], pos[1] + 2 * DIRS[plan.facing][1]]) : null });
  };
  /** A click while aiming fires at the clicked tile (the hover state may not have rendered yet, so aim from the click itself). */
  const sendAimed = (x: number, y: number) => {
    if (!canAct || !view || plan.sel == null) return;
    const s = view.skills[plan.sel];
    const facing = s.shape === "target" || !same(pos, [x, y]) ? facingToward(pos, [x, y]) : plan.facing;
    send("/tactics/act", { skill: s.id, move: plan.dest, facing, target: s.shape === "target" ? [x, y] : null });
  };
  /** The mouse over a tile while a skill is picked: the pattern snaps to the nearest facing, a blast to that tile. */
  const hover = (x: number, y: number) => {
    if (!canAct || !skill) return;
    if (aiming) setPlan((p) => ({ ...p, target: [x, y], facing: facingToward(pos, [x, y]) }));
    else if (!same(pos, [x, y])) setPlan((p) => ({ ...p, facing: facingToward(pos, [x, y]) }));
  };

  const over = !!view?.summary;
  const pressing = !!view?.press && !busy && !over;
  useKeys("Battle", [
    ...Object.entries(ARROWS).map(([k, dir]) => ({ keys: [k], label: `Walk / turn the aim ${dir}`, run: () => step(dir) })),
    ...(view?.skills ?? []).slice(0, 9).map((s, i) => ({ keys: [String(i + 1)], label: s.name, run: () => pick(i) })),
    { keys: ["enter"], label: "Fire the aimed skill", run: () => plan.sel != null && fire(plan.sel), hidden: true },
    { keys: ["space"], label: "Fire the aimed skill / wait (end turn)", run: () => fire(plan.sel) },
    { keys: ["backspace"], label: "Undo the walk", run: () => me && setPlan({ dest: null, facing: me.facing, sel: null, target: null }) },
    { keys: ["escape"], label: "Drop the skill / forfeit", run: () => (plan.sel != null ? setPlan({ ...plan, sel: null }) : setConfirm(true)) },
  ], { modal: true, active: !!view && !confirm && !over && !pressing });
  useKeys("Forfeit?", [
    { keys: ["enter", "y"], label: "Yes, give up", run: () => post("/tactics/forfeit").finally(() => onExit(false)) },
    { keys: ["escape", "n"], label: "No, keep fighting", run: () => setConfirm(false) },
  ], { modal: true, active: confirm });
  useKeys("Result", [{ keys: ["enter", "escape", "space"], label: "Leave the battle", run: () => onExit(true) }], { modal: true, active: over });

  if (!view || !me) {
    return <div class="bt"><div class="bt-msg">{error ?? "Walking into the grass…"}{error && <button onClick={() => onExit(false)}>Back</button>}</div></div>;
  }
  const { w, h } = view.board;
  const aimed = skill ? aimTiles(skill, pos, plan.facing, plan.target, view) : { tiles: [], ok: true, reach: [] as number[][] };
  const preview = aimed.tiles;
  const charged = view.charges.filter((c) => !c.yours).flatMap((c) => c.tiles);
  const mine = view.charges.filter((c) => c.yours).flatMap((c) => c.tiles);
  const has = (list: number[][], x: number, y: number) => list.some((t) => t[0] === x && t[1] === y);
  const byId = (id: string) => view.units.find((u) => u.id === id)!;
  const tiles = [];
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const cls = ["bt-tile", (x + y) % 2 ? "alt" : "", canAct && has(reach, x, y) ? "reach" : "", plan.dest && same(plan.dest, [x, y]) ? "dest" : "",
      has(preview, x, y) ? "aim" : "", has(aimed.reach, x, y) ? "range" : "", has(charged, x, y) ? "danger" : "", has(mine, x, y) ? "mine" : "", skill && !aimed.ok ? "bad" : ""].join(" ");
    tiles.push(<div class={cls} key={`${x},${y}`} onMouseEnter={() => hover(x, y)} onClick={() => {
      if (skill) { hover(x, y); return plan.sel != null && (aiming ? aimTiles(skill, pos, facingToward(pos, [x, y]), [x, y], view).ok : true) && sendAimed(x, y); }
      if (!canAct || !has(reach, x, y)) return;
      const cur = pos;
      const dir = Math.abs(x - cur[0]) >= Math.abs(y - cur[1]) ? (x > cur[0] ? "right" : x < cur[0] ? "left" : plan.facing) : y > cur[1] ? "down" : "up";
      setPlan({ ...plan, dest: same([x, y], [me.x, me.y]) ? null : [x, y], facing: dir });
    }} />);
  }
  const msg = over ? "" : pressing ? (view.press!.kind === "crit" ? "Critical! Press to land it!" : "A big hit! Press to block!")
    : !view.your_turn ? "Foes are moving…" : plan.sel != null ? skill?.shape === "target" ? `${skill.name}: point at a lit tile, click or Space to fire.` : `${skill?.name}: point where to strike, click or Space to fire.` : "Your turn: walk with the arrows, then pick a skill.";

  return (
    <div class="bt">
      <div class="bt-top">
        <div class="bt-order">
          {view.order.slice(0, 8).map((id, i) => <span class={`bt-chip ${byId(id).side} ${i === 0 ? "now" : ""}`} key={i}><Icon art={byId(id).art} icon={byId(id).icon} size={26} /></span>)}
        </div>
        <div class="bt-hp"><span class="bt-hp-fill" style={{ width: `${(100 * me.hp) / me.max_hp}%` }} /><b>{me.hp} / {me.max_hp}</b></div>
      </div>
      <div class="bt-board" style={{ "--w": w, "--h": h }}>
        <div class="bt-grid">{tiles}</div>
        {view.units.filter((u) => u.alive).map((u) => (
          <div class={`bt-unit ${u.side} f-${u.facing} ${flash[u.id] ? "flash" : ""}`} key={u.id}
            style={{ left: `calc(${(u.id === me.id ? pos[0] : u.x)} * var(--t))`, top: `calc(${(u.id === me.id ? pos[1] : u.y)} * var(--t))` }}>
            <Icon art={u.art} icon={u.icon} size={u.boss ? 48 : 40} title={u.name} />
            <span class="bt-face" />
            <span class="bt-bar"><span style={{ width: `${(100 * u.hp) / u.max_hp}%` }} /></span>
          </div>
        ))}
        {floats.map((f) => <span class={`bt-float ${f.crit ? "crit" : ""} ${f.foe ? "foe" : "me"}`} key={f.id} style={{ left: `calc(${f.x} * var(--t))`, top: `calc(${f.y} * var(--t))` }}>{f.text}</span>)}
        {pressing && <PressBar kind={view.press!.kind} onDone={(q) => send("/tactics/press", { quality: q })} />}
      </div>
      <p class="bt-msg">{error ?? msg}</p>
      <div class="bt-skills">
        {view.skills.slice(0, 4).map((s, i) => (
          <button class={`bt-skill ${plan.sel === i ? "on" : ""}`} key={s.id} disabled={!canAct || !s.ready} onClick={() => pick(i)} title={s.description}>
            <span class="bt-skill-name">{s.name}</span>
            <small>{s.ready ? (s.charged ? "charges" : s.shape === "target" ? `blast, range ${s.range}` : s.shape === "ray" ? `line ${s.range}` : s.move ? "dash" : s.power ? `${s.pattern.length} tile${s.pattern.length === 1 ? "" : "s"}` : "self") : `wait ${s.cooldown}`}</small>
            <Key k={String(i + 1)} />
          </button>
        ))}
        <button class="bt-skill" disabled={!canAct} onClick={() => fire(null)}><span class="bt-skill-name">Wait</span><small>end turn</small><Key k="Space" /></button>
      </div>
      {confirm && <div class="bt-modal"><b>Forfeit the fight?</b><span>You keep nothing from it.</span><div><button onClick={() => post("/tactics/forfeit").finally(() => onExit(false))}>Give up <Key k="Enter" /></button><button onClick={() => setConfirm(false)}>Keep fighting <Key k="Esc" /></button></div></div>}
      {view.summary && (
        <div class="bt-modal result">
          <b class="display">{view.summary.outcome === "win" ? "Victory!" : "Defeated"}</b>
          {view.summary.outcome === "win" ? (
            <>
              <span>{view.summary.kills} down · {view.summary.xp} combat xp{view.summary.bits ? ` · ${view.summary.bits} bits` : ""}</span>
              {view.summary.items.map((i) => <span key={i.name}>{i.quantity} × {i.name}</span>)}
              {view.summary.part && <span>{view.summary.part}</span>}
            </>
          ) : <span>Nothing lost. Try again.</span>}
          <button class="primary" onClick={() => onExit(true)}>Leave <Key k="Enter" /></button>
        </div>
      )}
    </div>
  );
}

/** One sweep of a marker over a gold spot. Press once (Space / Enter / click); the quality (1 = dead centre) is all the server hears. */
function PressBar({ kind, onDone }: { kind: string; onDone: (q: number) => void }) {
  const spot = useRef(0.2 + Math.random() * 0.6);
  const half = 0.11;
  const [x, setX] = useState(0);
  const [result, setResult] = useState<number | null>(null);
  const xRef = useRef(0);
  const done = useRef(false);
  const finish = (q: number) => {
    if (done.current) return;
    done.current = true;
    setResult(q);
    sfx(q >= 0.85 ? "perfect" : q > 0 ? "good" : "missed");
    setTimeout(() => onDone(q), 450);
  };
  useEffect(() => {
    let last = performance.now(), raf = 0;
    const tick = (now: number) => {
      xRef.current += (now - last) / 1400; // one pass in 1.4 s
      last = now;
      if (xRef.current >= 1) return finish(0); // it ran out: that is a miss
      setX(xRef.current);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, []);
  const press = () => finish(Math.max(0, 1 - Math.abs(xRef.current - spot.current) / half));
  useKeys("Press", [{ keys: ["space", "enter"], label: kind === "crit" ? "Land the crit" : "Block", run: press }], { modal: true });
  const word = result == null ? null : landing(result);
  return (
    <div class="bt-press" onClick={press}>
      <b>{kind === "crit" ? "CRIT" : "BLOCK"}</b>
      <div class="bt-press-bar">
        <span class="bt-press-spot" style={{ left: `${(spot.current - half) * 100}%`, width: `${half * 200}%` }} />
        <span class="bt-press-mark" style={{ left: `${x * 100}%` }} />
      </div>
      <small>{word ? word.word : <>Press <Key k="Space" /></>}</small>
    </div>
  );
}
