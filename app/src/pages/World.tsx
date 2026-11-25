// The World: walk an island's tile grid and do every skill on its tiles (docs/plans/app-world.md). The server owns the area (its map,
// every node's hp and regrowth) and checks every action; the page moves the player itself (no round trip per step) and sends, with
// each action, the tile it stands on and the tile it acts on.
//
// Drawn on a plain 2D canvas, not Phaser: the map IS the game, so it must show with Low effects on too. Low effects only drops the
// step glide, the glow pulse, the hit shake and the floating numbers (the loot log on the page says it all anyway).
import { useEffect, useRef, useState } from "preact/hooks";
import { GameError, get, LoggedOut, post } from "../api";
import { go } from "../router";
import { type SceneKey, SceneFrame } from "../scenes/SceneFrame";
import { useSettings } from "../settings";
import { KeyButton, useKeys } from "../ui/keys";
import { StationPanel } from "../world/Stations";
import type { Item } from "../types";
import { Icon } from "../ui/Icon";
import { byCode, CHAR_H, CHAR_W, drawChar, drawTile, type HandMap, type Legend, loadLegend, type TileKind, tileUrl } from "../world/tiles";

interface NodeView { x: number; y: number; kind: string; rare: boolean; hp: number; max_hp: number; down_for: number; gone: boolean }
interface Stack { id: string; name: string; quantity: number }
interface CaveView { label: string; floor: number; pressure: number; risk: number; warning: string; pack: Stack[] }
interface ToolSlot { skill: string; tool: (Item & { power: number; quality: string | null }) | null }
interface VisitView { tools?: ToolSlot[]; map: HandMap; wild: string; spawn: [number, number]; nodes: NodeView[]; people: Record<string, string>; swirls: [number, number][]; cave: CaveView | null }
interface Reward { items: { id: string; name: string; quantity: number }[]; bits: number; xp: number; notes: string[] }
interface ActView {
  kind: "hit" | "open" | "cast" | "nothing"; at: [number, number]; opens: string; damage: number; node: NodeView | null;
  reward: Reward | null; npc: { id: string; name: string; lines: string[] } | null;
  line: { bite_in: number; window: number } | null; swirls: [number, number][] | null;
  cave: CaveView | null; visit: VisitView | null;
  mined: { found: Stack[]; collapsed: boolean; lost: Stack[]; lifeline: boolean } | null;
  banked: { outcome: string; items: Stack[]; xp: number; notes: string[] } | null;
}
interface CatchView { fish: { name: string; quantity: number }; size: number; xp: number; haul: { name: string; quantity: number }[]; bits: number; notes: string[] }

const TILE = 48; // 16px art at 3x
const SPEED = 4.2; // walking speed, tiles a second (movement is free, by the clock: never by the frame rate)
const BODY_W = 0.3, BODY_H = 0.2; // half the size of the feet's collision box, in tiles (slim, so you slip past corners)
const STRIDE = 0.45; // tiles walked per step of the walk cycle
const ACT_GAP_MS = 160; // holding Space chops this often at most
const DIRS: Record<string, [number, number]> = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] };
const KEYS: SceneKey[] = [
  { k: "w", label: "Move (or arrows)" },
  { k: "space", label: "Use / chop what you face" },
  { k: "e", label: "Use (same as Space)" },
];
const FISH_KEYS: SceneKey[] = [{ k: "space", label: "Pull it up when it bites!" }, { k: "w", label: "Walk away (lets it go)" }];
const HOW_TO = (
  <>
    <p>Walk the island and find things to do. Trees, bushes, the shore, the forge: walk up to them and act.</p>
    <p><b>WASD</b> or the arrows walk (diagonals too). <b>Space</b> (or <b>E</b>) acts on the tile you face: chop a tree (it takes a few hits),
      talk to someone, use a station. Hold it to keep chopping.</p>
    <p>Or use the mouse: click a tile to walk there, click a tree or a person to walk up and act.</p>
    <p>Face the water and press <b>Space</b> to cast. When the bobber dips (<b>!</b>), press <b>Space</b> again to pull it up.</p>
    <p>In the <b>quarry</b>, break rock and ore veins (a few hits each) for your pack. Every tile you break adds pressure and digs a
      little deeper (richer ore), and the rock may come down (the chance is always shown): that loses part of the pack. Bank it at the
      <b>minecart</b>.</p>
    <p>A <b>glowing</b> tree pays double. A <b>swirl</b> on the water is a big fish: it opens the full fishing fight.
      Somewhere in the woods there is a clearing with no path to it.</p>
  </>
);

interface Pop { x: number; y: number; text: string; color: string; at: number }

/** Everything the frame loop reads and writes, kept out of Preact state so moving never re-renders the page. */
interface Game {
  visit: VisitView | null;
  ground: Map<string, TileKind>;
  objects: Map<string, TileKind>;
  nodes: Map<string, NodeView>;
  nodesAt: number; // when `nodes` was read (down_for counts from then)
  pos: [number, number]; // the tile the feet are on (what the server is told you stand on)
  x: number; // the feet, in tiles (free: not locked to the grid)
  y: number;
  moving: boolean;
  dist: number; // tiles walked (drives the walk cycle)
  lastFrame: number;
  facing: [number, number];
  held: string[]; // directions held, newest last
  path: [number, number][];
  then: [number, number] | null; // act on this when the path ends
  busy: boolean;
  lastAct: number;
  pops: Pop[];
  shake: { x: number; y: number; at: number } | null;
  hover: [number, number] | null;
  swirls: Set<string>;
  steps: number; // tiles walked (which foot leads)
  actedAt: number; // the last action (the swing pose)
  line: { at: [number, number]; biteAt: number; until: number } | null; // a quick cast in the water (performance.now() times)
}

const k = (x: number, y: number) => `${x},${y}`;
/** Where you stood, so coming back from another page (the fishing fight) puts you back on the same tile. */
let lastSpot: { map: string; pos: [number, number] } | null = null;

export function World({ active = true, onBanked, onLoggedOut }: { active?: boolean; onBanked: () => void; onLoggedOut: () => void }) {
  const { lowEffects } = useSettings();
  const [legend, setLegend] = useState<Legend | null>(null);
  const [title, setTitle] = useState("Exploring");
  const [note, setNote] = useState<{ text: string; bad?: boolean } | null>(null);
  const [log, setLog] = useState<{ id: number; text: string; rare?: boolean }[]>([]);
  const [talk, setTalk] = useState<{ name: string; lines: string[]; i: number; portrait: string } | null>(null);
  const [soon, setSoon] = useState<string | null>(null);
  const [fishing, setFishing] = useState<"" | "waiting" | "bite">("");
  const [cave, setCave] = useState<CaveView | null>(null);
  const [tools, setTools] = useState<ToolSlot[]>([]);
  // things that fade out before they go (a card, the bite banner, a note)
  const [talkShown, talkLeaving] = useFade(talk);
  const [soonShown, soonLeaving] = useFade(soon);
  const [noteShown, noteLeaving] = useFade(note);
  const [biteShown, biteLeaving] = useFade(fishing === "bite" ? "bite" : null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const host = useRef<HTMLDivElement>(null);
  const on = useRef(active); // (the frame loop reads it: a page open over the island stops walking and drawing)
  on.current = active;
  const mounted = useRef(false);
  useEffect(() => {
    if (!mounted.current) { mounted.current = true; return; } // (the first load is the legend effect's)
    if (active) {
      // back on the island: catch up on what changed meanwhile (a sail, a fight's catch, things that grew back)
      get<VisitView>("/world/visit").then(show).catch((e) => (e instanceof LoggedOut ? onLoggedOut() : enter("hub")));
    } else g.current.held = []; // (a key held as the page opened never gets its key-up here)
  }, [active]);
  const low = useRef(lowEffects);
  low.current = lowEffects;
  const g = useRef<Game>({
    visit: null, ground: new Map(), objects: new Map(), nodes: new Map(), nodesAt: 0, pos: [0, 0], x: 0.5, y: 0.5, moving: false, dist: 0, lastFrame: 0,
    facing: [0, 1], held: [], path: [], then: null, busy: false, lastAct: 0, pops: [], shake: null, hover: null,
    swirls: new Set(), line: null, steps: 0, actedAt: 0,
  });
  const logId = useRef(0);
  const fishingRef = useRef<"" | "waiting" | "bite">("");
  fishingRef.current = fishing;
  const modal = useRef(false); // a talk or station card is open (read by the frame loop, which keeps the first render's closures)
  modal.current = !!talk || !!soon;

  const fail = (e: unknown) => {
    if (e instanceof LoggedOut) return onLoggedOut();
    setNote({ text: (e as Error).message, bad: true });
  };
  const addLog = (text: string, rare = false) => setLog((l) => [{ id: ++logId.current, text, rare }, ...l].slice(0, 6));

  const show = (v: VisitView) => {
    const s = g.current;
    const same = !!s.visit && s.visit.map.id + s.visit.wild === v.map.id + v.wild; // (a refresh of the map you are on: stay put)
    s.visit = v;
    s.nodes = new Map(v.nodes.map((n) => [k(n.x, n.y), n]));
    s.nodesAt = performance.now();
    s.swirls = new Set(v.swirls.map(([x, y]) => k(x, y)));
    setCave(v.cave);
    if (v.tools) setTools(v.tools);
    setTitle(v.map.name || (v.wild ? "The wilds" : "Exploring"));
    if (same) return;
    const back = lastSpot && lastSpot.map === v.map.id + v.wild && walkable(...lastSpot.pos) ? lastSpot.pos : v.spawn;
    s.pos = [...back];
    s.x = back[0] + 0.5;
    s.y = back[1] + 0.5;
    lastSpot = null;
    endLine();
    s.path = [];
    s.then = null;
    s.facing = [0, 1];
  };

  const enter = (to: string, came_from = "") =>
    post<VisitView>("/world/enter", { to, came_from }).then((v) => { show(v); setNote(null); }).catch(fail);

  useEffect(() => {
    loadLegend().then((l) => {
      g.current.ground = byCode(l, "ground");
      g.current.objects = byCode(l, "object");
      setLegend(l);
      // pick up the visit you were on (back from the fight), else walk ashore at the hub
      get<VisitView>("/world/visit").then(show).catch((e) => (e instanceof LoggedOut ? onLoggedOut() : enter("hub")));
    }).catch(fail);
    return () => { const s = g.current; if (s.visit) lastSpot = { map: s.visit.map.id + s.visit.wild, pos: s.pos }; };
  }, []);

  // ---- fishing: the quick line ----
  const endLine = () => { g.current.line = null; setFishing(""); };
  const reel = async () => {
    const s = g.current;
    if (!s.line || s.busy) return;
    s.busy = true;
    const at = s.line.at;
    endLine();
    try {
      const r = await post<{ catch: CatchView }>("/world/reel");
      const c = r.catch;
      addLog(`Caught ${c.fish.name}${c.fish.quantity > 1 ? ` ×${c.fish.quantity}` : ""} (${c.size} cm)  ·  +${c.xp} xp${c.bits ? `  ·  ${c.bits} bits` : ""}`);
      c.haul.filter((h) => h.name !== c.fish.name).forEach((h) => addLog(`+ ${h.name} ×${h.quantity}`));
      c.notes.forEach((n) => addLog(n, true));
      s.pops.push({ x: at[0], y: at[1], text: c.fish.name, color: "#9ad1ff", at: performance.now() });
      onBanked();
    } catch (e) {
      if (e instanceof GameError) setNote({ text: e.message, bad: true });
      else fail(e);
    } finally {
      s.busy = false;
    }
  };

  // ---- the rules the client needs to walk (the server checks again on every action) ----
  const inside = (x: number, y: number) => { const m = g.current.visit?.map; return !!m && x >= 0 && y >= 0 && x < m.width && y < m.height; };
  const walkable = (x: number, y: number) => {
    const s = g.current;
    if (!inside(x, y)) return false;
    const m = s.visit!.map;
    return !!s.ground.get(m.ground[y][x])?.walk && (!!s.objects.get(m.objects[y][x])?.walk || rubble(s.nodes.get(k(x, y))));
  };
  /** A broken rock you can walk on (until its timer runs out: then it has grown back; -1 = never, cave rock). */
  const rubble = (n: NodeView | undefined) => !!n?.gone && (n.down_for < 0 || (performance.now() - g.current.nodesAt) / 1000 < n.down_for);
  /** Can the feet's box stand here (x, y in tiles)? Every corner must be on a walkable tile. */
  const free = (x: number, y: number) => {
    for (const cx of [x - BODY_W, x + BODY_W - 0.001]) for (const cy of [y - BODY_H, y + BODY_H - 0.001]) if (!walkable(Math.floor(cx), Math.floor(cy))) return false;
    return true;
  };
  const actionable = (x: number, y: number) => {
    const s = g.current;
    if (!inside(x, y)) return false;
    const o = s.objects.get(s.visit!.map.objects[y][x]);
    if (rubble(s.nodes.get(k(x, y)))) return false;
    return !!(o?.opens || o?.skill || s.ground.get(s.visit!.map.ground[y][x])?.fish);
  };

  /** Shortest walk to `goal` (or, for something you can't stand on, to a tile next to it). */
  const route = (goal: [number, number]): [number, number][] | null => {
    const s = g.current;
    const targets = walkable(...goal) ? [goal] : Object.values(DIRS).map(([dx, dy]) => [goal[0] + dx, goal[1] + dy] as [number, number]).filter((t) => walkable(...t));
    if (!targets.length) return null;
    const want = new Set(targets.map((t) => k(...t)));
    const prev = new Map<string, string | null>([[k(...s.pos), null]]);
    const queue: [number, number][] = [s.pos];
    while (queue.length) {
      const cur = queue.shift()!;
      if (want.has(k(...cur))) {
        const out: [number, number][] = [];
        for (let at: string | null = k(...cur); at && at !== k(...s.pos); at = prev.get(at)!) out.unshift(at.split(",").map(Number) as [number, number]);
        return out;
      }
      for (const [dx, dy] of Object.values(DIRS)) {
        const n: [number, number] = [cur[0] + dx, cur[1] + dy];
        if (!prev.has(k(...n)) && walkable(...n)) { prev.set(k(...n), k(...cur)); queue.push(n); }
      }
    }
    return null;
  };

  // ---- acting ----
  const act = async (target: [number, number]) => {
    const s = g.current;
    const now = performance.now();
    if (s.busy || now - s.lastAct < ACT_GAP_MS || modal.current) return;
    s.busy = true;
    s.lastAct = now;
    s.actedAt = now;
    try {
      const r = await post<ActView>("/world/act", { pos: s.pos, target });
      if (r.node) {
        s.nodes.set(k(r.node.x, r.node.y), r.node);
        s.nodesAt = performance.now();
      }
      if (r.kind === "hit") {
        s.shake = { x: target[0], y: target[1], at: performance.now() };
        if (r.damage) s.pops.push({ x: target[0], y: target[1], text: `-${r.damage}`, color: "#fff", at: performance.now() });
      }
      if (r.reward) reward(r.reward, target);
      if (r.kind === "cast" && r.line) {
        const biteAt = performance.now() + r.line.bite_in * 1000;
        s.line = { at: target, biteAt, until: biteAt + r.line.window * 1000 };
        setFishing("waiting");
        setNote(null);
      }
      if (r.swirls) s.swirls = new Set(r.swirls.map(([x, y]) => k(x, y)));
      if (r.cave) setCave(r.cave);
      if (r.mined) mined(r.mined, target);
      if (r.banked) banked(r.banked);
      if (r.visit) show(r.visit);
      if (r.kind === "open") opened(r);
    } catch (e) {
      if (e instanceof GameError) setNote({ text: e.message, bad: true });
      else fail(e);
    } finally {
      s.busy = false;
    }
  };

  const reward = (r: Reward, at: [number, number]) => {
    const parts = r.items.map((i) => `${i.name} ×${i.quantity}`);
    if (r.bits) parts.push(`${r.bits} bits`);
    addLog(`${parts.join(", ") || "Nothing"}  ·  +${r.xp} xp`);
    r.notes.forEach((n) => addLog(n, true));
    r.items.slice(0, 3).forEach((i, n) =>
      g.current.pops.push({ x: at[0], y: at[1], text: `+${i.quantity} ${i.name}`, color: "#f2d36b", at: performance.now() + n * 180 }));
    onBanked();
  };

  const mined = (m: NonNullable<ActView["mined"]>, at: [number, number]) => {
    if (m.collapsed) {
      addLog(`The roof came down!${m.lost.length ? ` Lost ${m.lost.map((l) => `${l.name} ×${l.quantity}`).join(", ")}.` : ""}`, true);
      return;
    }
    if (m.lifeline) addLog("The reactor held the roof (Lifeline): you dropped some of the pack.", true);
    m.found.forEach((f, n) => g.current.pops.push({ x: at[0], y: at[1], text: `+${f.quantity} ${f.name}`, color: "#f2d36b", at: performance.now() + n * 180 }));
    if (m.found.length) addLog(`Pack: ${m.found.map((f) => `${f.name} ×${f.quantity}`).join(", ")}`);
  };

  const banked = (b: NonNullable<ActView["banked"]>) => {
    const got = b.items.map((i) => `${i.name} ×${i.quantity}`).join(", ") || "nothing";
    addLog(`${b.outcome === "collapse" ? "Dug out of the rubble" : "Climbed out"} with ${got}  ·  +${b.xp} xp`, b.outcome === "collapse");
    b.notes.forEach((n) => addLog(n, true));
    onBanked();
  };

  const opened = (r: ActView) => {
    const v = g.current.visit!;
    if (r.opens === "npc" && r.npc) setTalk({ name: r.npc.name, lines: r.npc.lines, i: 0, portrait: `npc_${r.npc.id}` });
    else if (r.opens === "dock") go("map"); // the sea map: sail from here
    else if (r.opens.startsWith("wild:")) enter(r.opens);
    else if (r.opens === "exit") enter("hub", `wild:${v.wild}`);
    else if (r.opens === "swirl") go("fishing");
    else if (r.opens === "cave") enter("cave");
    else if (r.opens === "ladder_down" || r.opens === "ladder_up" || r.opens === "bank") { /* done on the server: r.visit, r.banked */ }
    else setSoon(r.opens);
  };

  const faced = (): [number, number] => [g.current.pos[0] + g.current.facing[0], g.current.pos[1] + g.current.facing[1]];

  // ---- keys ----
  const hold = (dir: string) => ({
    run: () => { const s = g.current; s.held = [...s.held.filter((d) => d !== dir), dir]; s.path = []; s.then = null; if (s.line) endLine(); },
    up: () => { g.current.held = g.current.held.filter((d) => d !== dir); },
  });
  useKeys("World", [
    { keys: ["w", "arrowup"], label: "Move up", ...hold("up") },
    { keys: ["s", "arrowdown"], label: "Move down", ...hold("down") },
    { keys: ["a", "arrowleft"], label: "Move left", ...hold("left") },
    { keys: ["d", "arrowright"], label: "Move right", ...hold("right") },
    { keys: ["space", "e"], label: "Use / chop / pull up", repeat: true, run: (e) => { if (g.current.line) { if (!e.repeat) reel(); } else act(faced()); } },
  ], { active: active && !talk && !soon });


  // ---- the frame loop: move, then draw ----
  useEffect(() => {
    let raf = 0;
    const frame = () => {
      raf = requestAnimationFrame(frame);
      const s = g.current;
      const cv = canvas.current;
      if (!s.visit || !cv || !host.current || !on.current) { g.current.lastFrame = 0; return; }
      const now = performance.now();
      if (s.line) {
        if (now >= s.line.until) { endLine(); addLog("It got away."); }
        else if (now >= s.line.biteAt && fishingRef.current !== "bite") setFishing("bite");
      }
      const dt = Math.min(0.05, (now - (s.lastFrame || now)) / 1000); // (a long pause, a hidden tab: never one huge jump)
      s.lastFrame = now;
      // where to go: the keys held (diagonals allowed), else the next waypoint of a clicked path
      let dx = 0, dy = 0;
      for (const d of s.held) { dx += DIRS[d][0]; dy += DIRS[d][1]; }
      if (!dx && !dy && s.path.length) {
        const [wx, wy] = [s.path[0][0] + 0.5, s.path[0][1] + 0.5];
        dx = wx - s.x;
        dy = wy - s.y;
        if (Math.hypot(dx, dy) < 0.08) { s.path.shift(); dx = dy = 0; }
      }
      const len = Math.hypot(dx, dy);
      s.moving = len > 0;
      if (len > 0) {
        dx /= len;
        dy /= len;
        // face the way you mostly go (four facings for the sprite and for what you act on)
        s.facing = Math.abs(dx) > Math.abs(dy) + 0.01 ? [Math.sign(dx), 0] : [0, Math.sign(dy)];
        const step = s.held.length ? SPEED * dt : Math.min(SPEED * dt, len); // (never overshoot a waypoint)
        const before = [s.x, s.y];
        const stuck = !free(s.x, s.y); // (something grew back under you: walk out of it freely)
        if (stuck || free(s.x + dx * step, s.y)) s.x += dx * step; // one axis at a time, so you slide along walls
        if (stuck || free(s.x, s.y + dy * step)) s.y += dy * step;
        const moved = Math.hypot(s.x - before[0], s.y - before[1]);
        s.dist += moved;
        if (!s.held.length && moved < 0.0005 && dt > 0) { s.path = []; s.then = null; } // a clicked path got caught on a corner: stop
        s.pos = [Math.floor(s.x), Math.floor(s.y)];
      } else if (s.then && !s.path.length) {
        const t = s.then;
        s.then = null;
        s.facing = [Math.sign(t[0] - s.pos[0]), Math.sign(t[1] - s.pos[1])];
        if (Math.abs(t[0] - s.pos[0]) + Math.abs(t[1] - s.pos[1]) === 1) act(t);
      }
      draw(cv, host.current, s, now);
    };
    raf = requestAnimationFrame(frame);
    return () => cancelAnimationFrame(raf);
  }, []);

  const draw = (cv: HTMLCanvasElement, box: HTMLDivElement, s: Game, now: number) => {
    const m = s.visit!.map;
    const W = box.clientWidth, H = box.clientHeight;
    const dpr = window.devicePixelRatio || 1; // draw at the screen's real pixels (Retina), so the art stays sharp
    if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) {
      cv.width = Math.round(W * dpr);
      cv.height = Math.round(H * dpr);
      cv.style.width = `${W}px`;
      cv.style.height = `${H}px`;
    }
    const ctx = cv.getContext("2d")!;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.imageSmoothingEnabled = false;
    ctx.clearRect(0, 0, W, H);
    // the player's box (a tile's size, its feet at s.x, s.y), on whole pixels so it never shimmers against the tiles
    const px = Math.round(s.x * TILE - TILE / 2), py = Math.round(s.y * TILE - TILE * 0.85);
    // camera: the player in the middle, held inside the map when the map is bigger than the view
    const clamp = (v: number, size: number, view: number) => (size <= view ? (size - view) / 2 : Math.max(0, Math.min(size - view, v)));
    const cx = Math.round(clamp(px + TILE / 2 - W / 2, m.width * TILE, W)), cy = Math.round(clamp(py + TILE / 2 - H / 2, m.height * TILE, H));
    const x0 = Math.max(0, Math.floor(cx / TILE)), y0 = Math.max(0, Math.floor(cy / TILE));
    const x1 = Math.min(m.width - 1, Math.ceil((cx + W) / TILE)), y1 = Math.min(m.height - 1, Math.ceil((cy + H) / TILE));
    const since = (now - s.nodesAt) / 1000;
    for (let y = y0; y <= y1; y++) {
      for (let x = x0; x <= x1; x++) {
        const sx = x * TILE - cx, sy = y * TILE - cy;
        drawTile(ctx, s.ground.get(m.ground[y][x]), sx, sy, TILE);
        const node = s.nodes.get(k(x, y));
        if (rubble(node)) { // broken rock: rubble you can walk on
          ctx.fillStyle = "rgba(40, 36, 44, 0.55)";
          for (const [rx, ry] of [[0.25, 0.6], [0.6, 0.35], [0.7, 0.7], [0.4, 0.3]]) ctx.fillRect(sx + TILE * rx, sy + TILE * ry, 5, 4);
          continue;
        }
        if (node && !node.gone && node.down_for - since > 0) { // a stump while it grows back
          ctx.fillStyle = "#6b4423";
          ctx.fillRect(sx + TILE * 0.38, sy + TILE * 0.55, TILE * 0.24, TILE * 0.2);
          continue;
        }
        if (s.swirls.has(k(x, y))) {
          const spin = low.current ? 0 : now / 400;
          ctx.strokeStyle = "rgba(255, 240, 160, 0.9)";
          ctx.lineWidth = 2;
          for (let r = 0; r < 3; r++) {
            ctx.beginPath();
            ctx.arc(sx + TILE / 2, sy + TILE / 2, 6 + r * 6, spin + r * 2, spin + r * 2 + Math.PI * 1.2);
            ctx.stroke();
          }
        }
        let ox = 0;
        if (s.shake && s.shake.x === x && s.shake.y === y && !low.current && now - s.shake.at < 160) ox = Math.sin((now - s.shake.at) / 18) * 3;
        if (node?.rare) {
          const pulse = low.current ? 0.6 : 0.45 + 0.25 * Math.sin(now / 300);
          ctx.fillStyle = `rgba(255, 220, 90, ${pulse})`;
          ctx.beginPath();
          ctx.arc(sx + TILE / 2, sy + TILE / 2, TILE * 0.55, 0, Math.PI * 2);
          ctx.fill();
        }
        const obj = s.objects.get(m.objects[y][x]);
        if (obj?.opens === "npc" && m.npcs[k(x, y)]) continue; // (drawn as a character below)
        drawTile(ctx, obj, sx + ox, sy, TILE);
        if (node && node.hp < node.max_hp) { // hp bar
          ctx.fillStyle = "rgba(0,0,0,0.6)";
          ctx.fillRect(sx + 6, sy - 4, TILE - 12, 6);
          ctx.fillStyle = node.rare ? "#f2d36b" : "#7cc65e";
          ctx.fillRect(sx + 7, sy - 3, (TILE - 14) * (node.hp / node.max_hp), 4);
        }
      }
    }
    // the bobber: it dips and a "!" shows on the bite
    if (s.line) {
      const [bx, by] = s.line.at;
      const bite = now >= s.line.biteAt;
      const bob = low.current ? 0 : Math.sin(now / (bite ? 60 : 300)) * (bite ? 3 : 1.5);
      ctx.strokeStyle = "rgba(255,255,255,0.6)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(px - cx + TILE / 2, py - cy + TILE / 2);
      ctx.lineTo(bx * TILE - cx + TILE / 2, by * TILE - cy + TILE / 2 + bob);
      ctx.stroke();
      ctx.fillStyle = "#e0475a";
      ctx.beginPath();
      ctx.arc(bx * TILE - cx + TILE / 2, by * TILE - cy + TILE / 2 + bob + (bite ? 4 : 0), 5, 0, Math.PI * 2);
      ctx.fill();
      if (bite) {
        ctx.font = "bold 26px sans-serif";
        ctx.fillStyle = "#f2d36b";
        ctx.textAlign = "center";
        ctx.fillText("!", bx * TILE - cx + TILE / 2, by * TILE - cy - 4);
      }
    }
    // people: a character standing on their tile, turned toward you when you are close, with their name over the head
    const charTop = TILE * (CHAR_H / CHAR_W) - TILE; // how far a character stands above its tile
    const actors: { y: number; draw: () => void }[] = [];
    for (const [key, id] of Object.entries(m.npcs)) {
      const [x, y] = key.split(",").map(Number);
      if (x < x0 - 1 || x > x1 + 1 || y < y0 - 1 || y > y1 + 1) continue;
      const near = Math.abs(x - s.pos[0]) + Math.abs(y - s.pos[1]) <= 3;
      const look: [number, number] = near ? (Math.abs(s.pos[0] - x) > Math.abs(s.pos[1] - y) ? [Math.sign(s.pos[0] - x), 0] : [0, Math.sign(s.pos[1] - y) || 1]) : [0, 1];
      actors.push({ y, draw: () => {
        shadow(x * TILE - cx, y * TILE - cy);
        if (!drawChar(ctx, id, look, 0, x * TILE - cx, y * TILE - cy, TILE)) drawTile(ctx, s.objects.get(m.objects[y][x]), x * TILE - cx, y * TILE - cy, TILE);
        const name = s.visit!.people[key];
        if (!name) return;
        ctx.font = "bold 12px sans-serif";
        ctx.textAlign = "center";
        const w = ctx.measureText(name).width + 10;
        ctx.fillStyle = "rgba(20,14,20,0.7)";
        ctx.fillRect(x * TILE - cx + TILE / 2 - w / 2, y * TILE - cy - charTop - 18, w, 16);
        ctx.fillStyle = "#fff";
        ctx.fillText(name, x * TILE - cx + TILE / 2, y * TILE - cy - charTop - 6);
      } });
    }
    // the faced tile, when there is something to do there; the hovered tile
    const [fx, fy] = [s.pos[0] + s.facing[0], s.pos[1] + s.facing[1]];
    if (actionable(fx, fy)) {
      ctx.strokeStyle = "rgba(255,255,255,0.85)";
      ctx.lineWidth = 2;
      ctx.strokeRect(fx * TILE - cx + 2, fy * TILE - cy + 2, TILE - 4, TILE - 4);
    }
    if (s.hover) {
      ctx.strokeStyle = "rgba(242,183,5,0.6)";
      ctx.lineWidth = 2;
      ctx.strokeRect(s.hover[0] * TILE - cx + 1, s.hover[1] * TILE - cy + 1, TILE - 2, TILE - 2);
    }
    // the player, and a little arrow for which way they face
    // the player: the step frames while walking (by distance walked), the swing pose just after an action
    const frame = now - s.actedAt < 180 ? 3 : s.moving ? (Math.floor(s.dist / STRIDE) % 2 ? 1 : 2) : 0;
    actors.push({ y: py / TILE, draw: () => {
      shadow(px - cx, py - cy);
      if (!drawChar(ctx, "player", s.facing, frame, px - cx, py - cy, TILE)) drawTile(ctx, { id: "player", color: "#3f8fd6" } as TileKind, px - cx, py - cy, TILE);
    } });
    actors.sort((a, b) => a.y - b.y).forEach((a) => a.draw()); // nearer the bottom draws on top
    function shadow(sx: number, sy: number) { // a soft shadow under the feet
      ctx.fillStyle = "rgba(0,0,0,0.28)";
      ctx.beginPath();
      ctx.ellipse(sx + TILE / 2, sy + TILE * 0.92, TILE * 0.3, TILE * 0.1, 0, 0, Math.PI * 2);
      ctx.fill();
    }
    if (s.line) { // a speech bubble over the head: "…" while waiting, a bouncing "!" on the bite
      const bite = now >= s.line.biteAt;
      const hop = bite && !low.current ? -Math.abs(Math.sin(now / 90)) * 4 : 0;
      const bx = px - cx + TILE / 2, by = py - cy - charTop - 14 + hop;
      ctx.fillStyle = bite ? "#f2d36b" : "rgba(255,255,255,0.92)";
      ctx.strokeStyle = "#2e1c2c";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.roundRect(bx - 16, by - 14, 32, 22, 7);
      ctx.fill();
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(bx - 4, by + 8);
      ctx.lineTo(bx, by + 14);
      ctx.lineTo(bx + 4, by + 8);
      ctx.fill();
      ctx.fillStyle = "#2e1c2c";
      ctx.font = "bold 16px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(bite ? "!" : "…", bx, by + 3);
    }
    // floating numbers
    if (!low.current) {
      ctx.font = "bold 14px sans-serif";
      s.pops = s.pops.filter((p) => now - p.at < 900);
      for (const p of s.pops) {
        const age = (now - p.at) / 900;
        if (age < 0) continue;
        ctx.globalAlpha = 1 - age;
        ctx.fillStyle = "rgba(0,0,0,0.7)";
        ctx.fillText(p.text, p.x * TILE - cx + TILE / 2 + 1, p.y * TILE - cy - age * 28 + 1);
        ctx.fillStyle = p.color;
        ctx.fillText(p.text, p.x * TILE - cx + TILE / 2, p.y * TILE - cy - age * 28);
        ctx.globalAlpha = 1;
      }
    } else s.pops = [];
  };

  // ---- the mouse: click to walk, click a thing to walk up and act ----
  const tileAt = (e: MouseEvent): [number, number] | null => {
    const s = g.current, cv = canvas.current;
    if (!s.visit || !cv) return null;
    const m = s.visit.map, r = cv.getBoundingClientRect();
    const W = r.width, H = r.height;
    const px = Math.round(s.x * TILE - TILE / 2), py = Math.round(s.y * TILE - TILE * 0.85);
    const clamp = (v: number, size: number, view: number) => (size <= view ? (size - view) / 2 : Math.max(0, Math.min(size - view, v)));
    const cx = clamp(px + TILE / 2 - W / 2, m.width * TILE, W), cy = clamp(py + TILE / 2 - H / 2, m.height * TILE, H);
    const x = Math.floor((e.clientX - r.left + cx) / TILE), y = Math.floor((e.clientY - r.top + cy) / TILE);
    return inside(x, y) ? [x, y] : null;
  };
  const click = (e: MouseEvent) => {
    const t = tileAt(e);
    const s = g.current;
    if (!t || modal.current) return;
    if (s.line) return void reel();
    const next = Math.abs(t[0] - s.pos[0]) + Math.abs(t[1] - s.pos[1]) === 1;
    if (next && actionable(...t)) {
      s.facing = [t[0] - s.pos[0], t[1] - s.pos[1]];
      s.path = [];
      act(t);
      return;
    }
    const path = route(t);
    if (!path) return setNote({ text: "You can't get there from here.", bad: true });
    s.path = path;
    s.held = [];
    s.then = actionable(...t) ? t : null;
  };

  if (!legend) return <div class="page-pad"><div class="card muted">{note?.text ?? "Walking ashore…"}</div></div>;

  return (
    <SceneFrame id="world" title={title} howTo={HOW_TO} keys={fishing ? FISH_KEYS : KEYS} guideKeys={KEYS} active={active} class="world">
      <div class="world-view" ref={host}>
        <canvas ref={canvas} onClick={click} onMouseMove={(e) => { g.current.hover = tileAt(e); }} onMouseLeave={() => { g.current.hover = null; }} />
      </div>
      <div class="world-hud">
        <div class="world-title display">{title}</div>
        {noteShown && <div class={`world-note ${noteShown.bad ? "error-text" : ""} ${noteLeaving ? "fade-out" : "fade-in"}`} onClick={() => setNote(null)}>{noteShown.text}</div>}
        {cave && (
          <div class="world-cave">
            <div class="row spread"><b>{cave.label}</b><span class={cave.risk >= 5 ? "error-text" : "muted"}>{cave.warning}</span></div>
            <div class="world-pressure"><div style={{ width: `${cave.pressure}%` }} /></div>
            <div class="small">Pressure {Math.round(cave.pressure)} · the roof may fall: <b>{cave.risk}%</b> per tile broken</div>
            <div class="small muted">Pack: {cave.pack.length ? cave.pack.map((i) => `${i.name} ×${i.quantity}`).join(", ") : "empty"}</div>
            <div class="small muted">{g.current.visit?.wild === "cave" ? "Take the ladder up to climb out and keep the pack." : "Bank the pack at the minecart."}</div>
          </div>
        )}
        <ul class="world-log">
          {log.map((l) => <li key={l.id} class={`fade-in ${l.rare ? "rare" : ""}`}>{l.text}</li>)}
        </ul>
      </div>
      <div class="world-tools" aria-label="Tools you hold">
        {tools.map((t) => (
          <div class={`world-tool ${t.tool ? "" : "none"}`} title={t.tool ? `${t.tool.name} · power ${t.tool.power}${t.tool.quality ? ` · ${t.tool.quality}` : ""}` : `No ${t.skill} tool`}>
            {t.tool ? <Icon art={t.tool.art} icon={t.tool.icon} size={36} /> : <span class="muted">–</span>}
            <span class="world-tool-skill">{t.skill}</span>
            {t.tool && <span class="world-tool-power num">{t.tool.power}</span>}
          </div>
        ))}
      </div>
      {biteShown && (
        <div class={`world-banner ${biteLeaving ? "fade-out" : "fade-in"}`} aria-live="assertive">
          <div class="world-banner-title display">Reel it in!</div>
          <div class="world-banner-sub"><KeyButton k="space" class="primary" onClick={reel}>Pull up</KeyButton></div>
        </div>
      )}
      {talkShown && (
        <Dialogue key={`${talkShown.name}:${talkShown.i}`} leaving={talkLeaving} name={talkShown.name} portrait={talkShown.portrait}
          line={talkShown.lines[talkShown.i]} last={talkShown.i + 1 >= talkShown.lines.length} typing={!lowEffects}
          onNext={() => setTalk((t) => (t && t.i + 1 < t.lines.length ? { ...t, i: t.i + 1 } : null))} onClose={() => setTalk(null)} />
      )}
      {soonShown && (
        <StationPanel kind={soonShown} leaving={soonLeaving} onClose={() => setSoon(null)} onLoggedOut={onLoggedOut}
          onChanged={() => { onBanked(); get<{ tools: ToolSlot[] }>("/world/tools").then((r) => setTools(r.tools)).catch(() => {}); }} />
      )}
    </SceneFrame>
  );
}

const FADE_MS = 180;

/** Keep a value on screen a moment after it goes, so it can fade out: [what to show, whether it is leaving]. */
function useFade<T>(value: T | null | ""): [T | null, boolean] {
  const [shown, setShown] = useState<T | null>(value || null);
  const [leaving, setLeaving] = useState(false);
  useEffect(() => {
    if (value) { setShown(value); setLeaving(false); return; }
    if (!shown) return;
    setLeaving(true);
    const t = setTimeout(() => { setShown(null); setLeaving(false); }, FADE_MS);
    return () => clearTimeout(t);
  }, [value]);
  return [value || shown, leaving && !value];
}

/** The talk box: the bottom quarter of the screen, the person's portrait on the left, the line typed out (Space finishes it, then
 * moves on). With Low effects the line shows at once. */
function Dialogue({ name, portrait, line, last, typing, leaving, onNext, onClose }: {
  name: string; portrait: string; line: string; last: boolean; typing: boolean; leaving: boolean; onNext: () => void; onClose: () => void;
}) {
  const [shown, setShown] = useState(typing ? 0 : line.length);
  useEffect(() => {
    if (shown >= line.length) return;
    const t = setTimeout(() => setShown((n) => Math.min(line.length, n + 2)), 22);
    return () => clearTimeout(t);
  }, [shown, line]);
  const done = shown >= line.length;
  const next = () => (done ? onNext() : setShown(line.length));
  useKeys("Talking", [
    { keys: ["space", "enter", "e"], label: "Next", run: next },
    { keys: ["escape"], label: "Stop talking", run: onClose },
  ], { modal: true, active: !leaving });
  return (
    <div class={`world-dialogue ${leaving ? "fade-out" : "fade-in"}`} onClick={next}>
      <div class="world-dialogue-portrait">
        <img src={tileUrl(portrait)} alt="" onError={(e) => { (e.target as HTMLImageElement).src = tileUrl("npc"); }} />
      </div>
      <div class="world-dialogue-text">
        <div class="world-dialogue-name display">{name}</div>
        <p>{line.slice(0, shown)}<span class="world-dialogue-rest">{line.slice(shown)}</span></p>
        <div class="world-dialogue-next">{done && <KeyButton k="space" class="small">{last ? "Goodbye" : "Next"}</KeyButton>}</div>
      </div>
    </div>
  );
}
