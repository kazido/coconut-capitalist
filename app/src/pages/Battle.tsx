// A tile battle (docs/plans/tile-combat.md): the board is a Phaser scene (scenes/battle/BattleScene.ts, 60fps gliding, effects); the turn
// strip, status line, skill bar and the result are DOM. The server owns everything (cococap/services/tactics.py); this page keeps the PLAN and
// sends it when you press READY: nothing a click does ever attacks.
//   Walk: click a dotted tile (or the arrows) to LOCK your move spot (a ghost of you stands there). Attack: pick a skill (1-4), then click
//   a tile to LOCK its aim (the pattern snaps to the nearest facing; blasts aim at the tile). Lock in any order. Space / READY sends it.
//   Esc clears the last lock (then drops the skill, then asks to forfeit). Effects are skipped on Low effects (the scene reads the flag).
import { useEffect, useRef, useState } from "preact/hooks";
import { post } from "../api";
import { PhaserView } from "../scenes/PhaserView";
import { battleScene } from "../scenes/battle/BattleScene";
import type { BBridge, BSkill, BView } from "../scenes/battle/types";
import { settings } from "../settings";
import { sfx } from "../sfx";
import { Icon } from "../ui/Icon";
import { Key, useKeys } from "../ui/keys";
import { landing } from "./StrikeBar";
import "../battle.css";

type View = BView;
interface Plan { moveLock: number[] | null; sel: number | null; aiming: boolean; aim: { facing: string; target: number[] | null } | null; order: ("move" | "aim")[]; hover: number[] | null }
const EMPTY: Plan = { moveLock: null, sel: null, aiming: false, aim: null, order: [], hover: null };

const DIRS: Record<string, number[]> = { right: [1, 0], left: [-1, 0], down: [0, 1], up: [0, -1] };
const ARROWS: Record<string, string> = { arrowright: "right", arrowleft: "left", arrowdown: "down", arrowup: "up" };
const same = (a: number[], b: number[]) => a[0] === b[0] && a[1] === b[1];
const dist = (a: number[], b: number[]) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]);
const facingToward = (from: number[], to: number[]) => {
  const dx = to[0] - from[0], dy = to[1] - from[1];
  return Math.abs(dx) >= Math.abs(dy) ? (dx >= 0 ? "right" : "left") : dy > 0 ? "down" : "up";
};
/** The same rotation as the server's (tactics.rotate): forward = facing, side = a quarter turn clockwise. */
function rotate(pos: number[], facing: string, pattern: number[][]): number[][] {
  const [fx, fy] = DIRS[facing];
  return pattern.map(([a, b]) => [pos[0] + a * fx + b * -fy, pos[1] + a * fy + b * fx]);
}
/** Self skills (a guard, a buff) have nothing to aim. */
const needsAim = (s: BSkill) => s.shape !== "facing" || s.pattern.length > 0 || s.move > 0;

/** The tiles a skill would hit from `from` (the same rules as the server's tactics.aim); `target` is the aimed tile for blasts. */
function aimTiles(s: BSkill, from: number[], facing: string, target: number[] | null, view: View): { tiles: number[][]; ok: boolean; reach: number[][] } {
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

/** Shortest walk from `a` to `b` through free tiles (for the dotted line); the server only checks the destination. */
function walk(view: View, a: number[], b: number[]): number[][] {
  const key = (t: number[]) => `${t[0]},${t[1]}`;
  const blocked = new Set(view.units.filter((u) => u.alive && u.id !== view.you).map((u) => key([u.x, u.y])));
  const prev = new Map<string, number[] | null>([[key(a), null]]);
  const queue = [a];
  while (queue.length) {
    const cur = queue.shift()!;
    if (same(cur, b)) break;
    for (const [dx, dy] of Object.values(DIRS)) {
      const n = [cur[0] + dx, cur[1] + dy];
      if (n[0] < 0 || n[1] < 0 || n[0] >= view.board.w || n[1] >= view.board.h || prev.has(key(n)) || blocked.has(key(n))) continue;
      prev.set(key(n), cur);
      queue.push(n);
    }
  }
  if (!prev.has(key(b))) return [];
  const path: number[][] = [];
  for (let c: number[] | null = b; c; c = prev.get(key(c)) ?? null) path.unshift(c);
  return path;
}

export function Battle({ zone, onExit, onLoggedOut }: { zone: string; onExit: (banked: boolean) => void; onLoggedOut: () => void }) {
  const [view, setView] = useState<View | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [plan, setPlan] = useState<Plan>(EMPTY);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [anim, setAnim] = useState(false); // the board is still playing the last answer
  const bridge = useRef<BBridge>({
    view: null, lowFx: false, feed: [], onHover: () => {}, onClick: () => {}, onIdle: () => {},
    tiles: { reach: [], hover: null, path: [], ghost: null, aim: [], aimLocked: false, aimBad: false, range: [], danger: [], mine: [] },
  }).current;

  const apply = (v: View, play = true) => {
    setError(null);
    bridge.view = v;
    if (play && v.events.length) bridge.feed.push({ events: v.events, view: v });
    setView(v);
    setPlan(EMPTY);
    if (v.summary) sfx(v.summary.outcome === "win" ? "loot" : "crash");
  };
  const inFlight = useRef(false); // (a double key press must not send two actions)
  const send = (path: string, body: unknown = {}) => {
    if (inFlight.current) return Promise.resolve();
    inFlight.current = true;
    setBusy(true);
    return post<View>(path, body).then((v) => apply(v, path !== "/tactics/start")).catch((e) => {
      if (e?.constructor?.name === "LoggedOut") onLoggedOut();
      else setError(e.message);
    }).finally(() => { inFlight.current = false; setBusy(false); });
  };
  useEffect(() => { send("/tactics/start", { zone }); }, [zone]);
  bridge.onIdle = (idle) => setAnim(!idle);
  bridge.lowFx = settings().lowEffects;

  const me = view?.units.find((u) => u.id === view.you);
  const pos0 = me ? [me.x, me.y] : [0, 0];
  const origin = plan.moveLock ?? pos0;
  const over = !!view?.summary && !anim;
  const pressing = !!view?.press && !busy && !anim && !view.summary;
  const canAct = !!view?.your_turn && !busy && !confirm && !anim;
  const skill = plan.sel != null ? view?.skills[plan.sel] : undefined;
  const aimed = view && skill && needsAim(skill) && plan.aim ? aimTiles(skill, origin, plan.aim.facing, plan.aim.target, view) : null;

  // ---- the plan: every change is a lock or an unlock; nothing here touches the server until READY ----
  const lockMove = (tile: number[] | null) =>
    setPlan((p) => ({ ...p, moveLock: tile && !same(tile, pos0) ? tile : null, order: [...p.order.filter((o) => o !== "move"), ...(tile && !same(tile, pos0) ? ["move" as const] : [])] }));
  const lockAim = (facing: string, target: number[] | null) =>
    setPlan((p) => ({ ...p, aim: { facing, target }, aiming: false, order: [...p.order.filter((o) => o !== "aim"), "aim" as const] }));
  const pick = (i: number) => {
    if (!canAct || !view?.skills[i]) return;
    if (plan.sel === i) return setPlan((p) => ({ ...p, sel: null, aiming: false, aim: null, order: p.order.filter((o) => o !== "aim") }));
    if (!view.skills[i].ready) return setError(`${view.skills[i].name} is recharging (${view.skills[i].cooldown}).`);
    setPlan((p) => ({ ...p, sel: i, aiming: needsAim(view.skills[i]), aim: null, order: p.order.filter((o) => o !== "aim") }));
  };
  const click = (tile: number[]) => {
    if (!canAct || !view) return;
    if (skill && plan.aiming) {
      const facing = same(tile, origin) ? (plan.aim?.facing ?? me?.facing ?? "right") : facingToward(origin, tile);
      if (skill.shape === "target" && !aimTiles(skill, origin, facing, tile, view).ok) return setError("Out of range: aim at a lit tile.");
      return lockAim(facing, skill.shape === "target" ? tile : null);
    }
    if (view.reachable.some((t) => same(t, tile)) || same(tile, pos0)) lockMove(plan.moveLock && same(plan.moveLock, tile) ? null : tile);
  };
  bridge.onClick = click;
  bridge.onHover = (t) => setPlan((p) => (p.hover && t && same(p.hover, t)) || (!p.hover && !t) ? p : { ...p, hover: t });
  const arrow = (dir: string) => {
    if (!canAct || !view) return;
    const [dx, dy] = DIRS[dir];
    if (skill && needsAim(skill)) { // turn the aim, or nudge a blast's tile
      if (skill.shape === "target") {
        const t = plan.aim?.target ?? plan.hover ?? origin;
        const n = [t[0] + dx, t[1] + dy];
        if (n[0] >= 0 && n[1] >= 0 && n[0] < view.board.w && n[1] < view.board.h) lockAim(dir, n);
      } else lockAim(dir, null);
      return;
    }
    const n = [origin[0] + dx, origin[1] + dy];
    if (view.reachable.some((t) => same(t, n)) || same(n, pos0)) lockMove(n);
  };
  const clearLast = () => {
    const last = plan.order[plan.order.length - 1];
    if (last === "aim") setPlan((p) => ({ ...p, aim: null, aiming: !!skill && needsAim(skill), order: p.order.slice(0, -1) }));
    else if (last === "move") setPlan((p) => ({ ...p, moveLock: null, order: p.order.slice(0, -1) }));
    else if (plan.sel != null) setPlan((p) => ({ ...p, sel: null, aiming: false }));
    else setConfirm(true);
  };
  const missing = skill && needsAim(skill) && !plan.aim;
  const ready = () => {
    if (!canAct || !view) return;
    if (missing) return setError(`Aim ${skill!.name} first: click a tile.`);
    send("/tactics/act", {
      skill: skill?.id ?? null, move: plan.moveLock, facing: plan.aim?.facing ?? null, target: skill?.shape === "target" ? plan.aim?.target : null,
    });
  };

  useKeys("Battle", [
    ...Object.entries(ARROWS).map(([k, dir]) => ({ keys: [k], label: `Walk / turn the aim ${dir}`, run: () => arrow(dir) })),
    ...(view?.skills ?? []).slice(0, 9).map((s, i) => ({ keys: [String(i + 1)], label: s.name, run: () => pick(i) })),
    { keys: ["space", "enter"], label: "READY: play your locked plan", run: ready },
    { keys: ["escape"], label: "Clear the last lock / forfeit", run: clearLast },
  ], { modal: true, active: !!view && !confirm && !over && !pressing });
  useKeys("Forfeit?", [
    { keys: ["enter", "y"], label: "Yes, give up", run: () => post("/tactics/forfeit").finally(() => onExit(false)) },
    { keys: ["escape", "n"], label: "No, keep fighting", run: () => setConfirm(false) },
  ], { modal: true, active: confirm });
  useKeys("Result", [{ keys: ["enter", "escape", "space"], label: "Leave the battle", run: () => onExit(true) }], { modal: true, active: over });

  if (!view || !me) {
    return <div class="bt"><div class="bt-msg">{error ?? "Walking into the grass…"}{error && <button onClick={() => onExit(false)}>Back</button>}</div></div>;
  }

  // what the board draws this frame
  const picking = !!skill && plan.aiming;
  const preview = picking && plan.hover && view ? aimTiles(skill!, origin, plan.hover && !same(plan.hover, origin) ? facingToward(origin, plan.hover) : "right", plan.hover, view) : null;
  const shown = aimed ?? preview;
  const hoverReach = !picking && canAct && plan.hover && view.reachable.some((t) => same(t, plan.hover!)) ? plan.hover : null;
  const pathTo = hoverReach ?? plan.moveLock;
  bridge.tiles = {
    reach: canAct && !picking ? view.reachable.filter((t) => !same(t, pos0)) : [],
    hover: !picking && canAct ? plan.hover : null,
    path: canAct && pathTo ? walk(view, pos0, pathTo) : [],
    ghost: plan.moveLock,
    aim: canAct ? (shown?.tiles ?? []) : [],
    aimLocked: !!aimed,
    aimBad: !!shown && !shown.ok,
    range: canAct && picking && skill?.shape === "target" ? aimTiles(skill, origin, "right", null, view).reach : [],
    danger: view.charges.filter((c) => !c.yours).flatMap((c) => c.tiles),
    mine: view.charges.filter((c) => c.yours).flatMap((c) => c.tiles),
  };
  const byId = (id: string) => view.units.find((u) => u.id === id)!;

  const moveTxt = plan.moveLock ? "Move: locked" : "Move: stay put (click a dot)";
  const atkTxt = !skill ? "Attack: pick a skill" : !needsAim(skill) ? `Attack: ${skill.name}` : plan.aim ? `Attack: ${skill.name} locked` : `Attack: aim ${skill.name} (click a tile)`;
  const status = error ?? (over ? "" : pressing ? (view.press!.kind === "crit" ? "Critical! Press to land it!" : "A big hit! Press to block!")
    : anim ? "…" : !view.your_turn ? "Foes are moving…" : `${moveTxt} · ${atkTxt}${missing ? "" : " · Space: READY"}`);

  return (
    <div class="bt">
      <div class="bt-top">
        <div class="bt-order">
          {view.order.slice(0, 8).map((id, i) => <span class={`bt-chip ${byId(id).side} ${i === 0 ? "now" : ""}`} key={i}><Icon art={byId(id).art} icon={byId(id).icon} size={26} /></span>)}
        </div>
        <div class="bt-hp"><span class="bt-hp-fill" style={{ width: `${(100 * me.hp) / me.max_hp}%` }} /><b>{me.hp} / {me.max_hp}</b></div>
      </div>
      <div class="bt-board" style={{ "--w": view.board.w, "--h": view.board.h }}>
        <PhaserView scene={battleScene} bridge={bridge as unknown as Record<string, number>} paused={false} off={false} />
        {pressing && <PressBar kind={view.press!.kind} onDone={(q) => send("/tactics/press", { quality: q })} />}
      </div>
      <p class="bt-status">{status}</p>
      <div class="bt-skills">
        {view.skills.slice(0, 4).map((s, i) => (
          <button class={`bt-skill ${plan.sel === i ? "on" : ""}`} key={s.id} disabled={!canAct || !s.ready} onClick={() => pick(i)}
            title={`${s.name}: ${s.description}${s.ready ? "" : ` (recharging: ${s.cooldown})`}${s.charged ? " Charges for a turn, lands when you next act." : ""}`}>
            <span class="bt-skill-name">{s.short}</span>
            <Key k={String(i + 1)} />
          </button>
        ))}
        <button class="bt-skill ready" disabled={!canAct || !!missing} onClick={ready} title="Play your locked move and attack (with nothing locked, you wait)">
          <span class="bt-skill-name">READY</span>
          <Key k="Space" />
        </button>
      </div>
      {confirm && <div class="bt-modal"><b>Forfeit the fight?</b><span>You keep nothing from it.</span><div><button onClick={() => post("/tactics/forfeit").finally(() => onExit(false))}>Give up <Key k="Enter" /></button><button onClick={() => setConfirm(false)}>Keep fighting <Key k="Esc" /></button></div></div>}
      {over && view.summary && (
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
