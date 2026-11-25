// A tile battle (docs/plans/tile-combat.md, slice 1): a flat top-down 10x5 board, the speed-meter turn strip, a skill bar whose
// patterns show as tinted tiles, red tint on a foe's charged hit, and a short timing press for crits and blocks.
// The server owns everything (cococap/services/tactics.py): this sends plain choices (a tile, a skill, a facing, a press quality
// 0..1) and draws what comes back. Keys: arrows walk / face, 1-4 pick a skill (again to use it), Space waits, Backspace undoes the
// plan, Esc forfeits (with a confirm). Effects (floating numbers, hit flash, sliding) are skipped on Low effects (CSS).
import { useEffect, useRef, useState } from "preact/hooks";
import { post } from "../api";
import { sfx } from "../sfx";
import type { Icon as IconData } from "../types";
import { Icon } from "../ui/Icon";
import { Key, useKeys } from "../ui/keys";
import { landing } from "./StrikeBar";
import "../battle.css";

interface U { id: string; name: string; side: string; x: number; y: number; facing: string; hp: number; max_hp: number; shield: number; alive: boolean; art: string[]; icon: IconData; boss: boolean }
interface Sk { id: string; name: string; description: string; ready: boolean; cooldown: number; pattern: number[][]; move: number; power: number }
interface Ev { t: string; unit?: string; amount?: number; crit?: boolean; x?: number; y?: number; kind?: string; quality?: number }
interface Summary { outcome: string; xp: number; kills: number; bits: number; items: { name: string; quantity: number }[]; part: string | null }
interface View {
  board: { w: number; h: number }; outcome: string | null; units: U[]; order: string[]; your_turn: boolean; you: string; move: number;
  reachable: number[][]; skills: Sk[]; charges: { unit: string; tiles: number[][] }[]; press: { kind: string } | null; events: Ev[]; summary: Summary | null;
}
interface Plan { dest: number[] | null; facing: string; sel: number | null }

const DIRS: Record<string, number[]> = { right: [1, 0], left: [-1, 0], down: [0, 1], up: [0, -1] };
const ARROWS: Record<string, string> = { arrowright: "right", arrowleft: "left", arrowdown: "down", arrowup: "up" };
const same = (a: number[], b: number[]) => a[0] === b[0] && a[1] === b[1];

/** The same rotation as the server's (tactics.rotate): forward = facing, side = a quarter turn clockwise. */
function rotate(pos: number[], facing: string, pattern: number[][]): number[][] {
  const [fx, fy] = DIRS[facing];
  return pattern.map(([a, b]) => [pos[0] + a * fx + b * -fy, pos[1] + a * fy + b * fx]);
}

export function Battle({ zone, onExit, onLoggedOut }: { zone: string; onExit: (banked: boolean) => void; onLoggedOut: () => void }) {
  const [view, setView] = useState<View | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [plan, setPlan] = useState<Plan>({ dest: null, facing: "right", sel: null });
  const [floats, setFloats] = useState<{ id: number; x: number; y: number; text: string; crit: boolean; foe: boolean }[]>([]);
  const [flash, setFlash] = useState<Record<string, number>>({});
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const nextId = useRef(1);

  const apply = (v: View) => {
    setError(null);
    setView(v);
    const me = v.units.find((u) => u.id === v.you);
    setPlan({ dest: null, facing: me?.facing ?? "right", sel: null });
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

  const step = (dir: string) => {
    if (!canAct) return;
    const [dx, dy] = DIRS[dir];
    const nxt = [pos[0] + dx, pos[1] + dy];
    const ok = reach.some((t) => same(t, nxt));
    setPlan({ ...plan, facing: dir, dest: ok ? (me && same(nxt, [me.x, me.y]) ? null : nxt) : plan.dest });
  };
  const fire = (idx: number | null) => {
    if (!canAct || !view) return;
    const s = idx != null ? view.skills[idx] : null;
    if (idx != null && !s?.ready) return;
    send("/tactics/act", { skill: s?.id ?? null, move: plan.dest, facing: plan.facing });
  };
  const pick = (i: number) => {
    if (!canAct || !view?.skills[i]) return;
    if (plan.sel === i) fire(i);
    else setPlan({ ...plan, sel: i });
  };

  const over = !!view?.summary;
  const pressing = !!view?.press && !busy && !over;
  useKeys("Battle", [
    ...Object.entries(ARROWS).map(([k, dir]) => ({ keys: [k], label: `Walk / face ${dir}`, run: () => step(dir) })),
    ...(view?.skills ?? []).slice(0, 9).map((s, i) => ({ keys: [String(i + 1)], label: s.name, run: () => pick(i) })),
    { keys: ["enter"], label: "Use the picked skill", run: () => plan.sel != null && fire(plan.sel) },
    { keys: ["space"], label: "Wait (end turn)", run: () => fire(null) },
    { keys: ["backspace"], label: "Undo the plan", run: () => me && setPlan({ dest: null, facing: me.facing, sel: null }) },
    { keys: ["escape"], label: "Forfeit", run: () => setConfirm(true) },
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
  // the planned dash, then the pattern from where you would end up
  let from = pos;
  if (skill?.move) {
    const [dx, dy] = DIRS[plan.facing];
    let cur = pos;
    for (let i = 0; i < skill.move; i++) {
      const nxt = [cur[0] + dx, cur[1] + dy];
      if (nxt[0] < 0 || nxt[1] < 0 || nxt[0] >= w || nxt[1] >= h || view.units.some((u) => u.alive && u.id !== me.id && u.x === nxt[0] && u.y === nxt[1])) break;
      cur = nxt;
    }
    from = cur;
  }
  const preview = skill ? rotate(from, plan.facing, skill.pattern).filter((t) => t[0] >= 0 && t[1] >= 0 && t[0] < w && t[1] < h) : [];
  const charged = view.charges.flatMap((c) => c.tiles);
  const has = (list: number[][], x: number, y: number) => list.some((t) => t[0] === x && t[1] === y);
  const byId = (id: string) => view.units.find((u) => u.id === id)!;
  const tiles = [];
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const cls = ["bt-tile", (x + y) % 2 ? "alt" : "", canAct && has(reach, x, y) ? "reach" : "", plan.dest && same(plan.dest, [x, y]) ? "dest" : "",
      has(preview, x, y) ? "aim" : "", has(charged, x, y) ? "danger" : ""].join(" ");
    tiles.push(<div class={cls} key={`${x},${y}`} onClick={() => {
      if (!canAct || !has(reach, x, y)) return;
      const cur = pos;
      const dir = Math.abs(x - cur[0]) >= Math.abs(y - cur[1]) ? (x > cur[0] ? "right" : x < cur[0] ? "left" : plan.facing) : y > cur[1] ? "down" : "up";
      setPlan({ ...plan, dest: same([x, y], [me.x, me.y]) ? null : [x, y], facing: dir });
    }} />);
  }
  const msg = over ? "" : pressing ? (view.press!.kind === "crit" ? "Critical! Press to land it!" : "A big hit! Press to block!")
    : !view.your_turn ? "Foes are moving…" : plan.sel != null ? `${skill?.name}: press ${plan.sel + 1} again or Enter to use it.` : "Your turn: walk with the arrows, then pick a skill.";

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
            <small>{s.ready ? (s.move ? "dash" : s.power ? `${s.pattern.length} tile${s.pattern.length === 1 ? "" : "s"}` : "self") : `wait ${s.cooldown}`}</small>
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
