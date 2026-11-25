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
import { Key, KeyButton, useKeys } from "../ui/keys";
import { useFade } from "../ui/fade";
import { CocoTools } from "../world/CocoTools";
import { Dialogue } from "../world/Dialogue";
import { StationPanel } from "../world/Stations";
import { Toasts, useToasts } from "../world/Toasts";
import type { Item } from "../types";
import { artUrl } from "../ui/Icon";
import { sfx, type Sfx } from "../sfx";
import { byCode, CHAR_H, CHAR_W, drawChar, drawTile, type HandMap, type Legend, loadLegend, type TileKind } from "../world/tiles";

interface NodeView { span?: number; ax?: number; ay?: number; x: number; y: number; kind: string; rare: boolean; hp: number; max_hp: number; down_for: number; gone: boolean; fresh: number[] }
const toolImgs = new Map<string, HTMLImageElement>();
interface Rules { auto_swing: number; min_gap: number; spots: { count: number; wear_per_hit: number; min_fresh: number; recover: number }; bar: { good: number; perfect: number } }
interface Combo { steps: string[]; i: number; presses: string[]; until: number; seconds: number; slack: number }
interface Stack { id: string; name: string; quantity: number }
interface CaveView { label: string; floor: number; pressure: number; risk: number; warning: string; pack: Stack[] }
interface ToolSlot { skill: string; tool: (Item & { power: number; quality: string | null }) | null }
interface VisitView { tools?: ToolSlot[]; map: HandMap; wild: string; spawn: [number, number]; nodes: NodeView[]; people: Record<string, string>; swirls: [number, number][]; cave: CaveView | null; rules: Rules }
interface Reward { items: { id: string; name: string; quantity: number }[]; bits: number; xp: number; notes: string[] }
interface ActView {
  kind: "hit" | "open" | "cast" | "nothing"; at: [number, number]; opens: string; damage: number; crit: boolean; node: NodeView | null;
  reward: Reward | null; npc: { id: string; name: string; lines: string[] } | null;
  line: { bite_in: number; window: number } | null; swirls: [number, number][] | null;
  cave: CaveView | null; visit: VisitView | null;
  mined: { found: Stack[]; collapsed: boolean; lost: Stack[]; lifeline: boolean } | null;
  banked: { outcome: string; items: Stack[]; xp: number; notes: string[] } | null;
}
interface CatchView { fish: { id?: string; name: string; quantity: number }; size: number; xp: number; haul: { id?: string; name: string; quantity: number }[]; bits: number; notes: string[] }

const TILE = 48; // 16px art at 3x
const WALK = 5, RUN = 9; // tiles a second, by the clock (never by the frame rate)
const STRIDE = 0.5; // tiles walked per step of the walk cycle
const BAR_MS = 2400; // the mining bar's marker crosses and comes back in this long (slow enough to learn)
const HIT_MS = 380; // after a strike the bar shows where it landed for this long, shaking, with the word
const QTE_TIME = 0.25; // during a crit the world (the harvest, the sparks) runs at this speed; the bar's marker does not slow
const LEAD_MS = 400; // a crit's lead-in: the camera eases toward the node and the world slows; Space is ignored, then the bar starts
const OUT_MS = 450; // after the press has landed, the camera eases back out this long
const ZOOM = 0.45; // how much closer the camera gets at the crit's peak (+45%)
const BAR_GIVE_UP = 6000; // an unanswered bar closes after this long (the server's bar_window is longer)
const ease = (t: number) => { const c = Math.max(0, Math.min(1, t)); return c * c * (3 - 2 * c); }; // smoothstep
const QUEUE_MAX = 8; // presses waiting to be sent: a spammer's presses wait their turn instead of vanishing
const BAR_HALF = 0.25; // how far from the bar's centre a press still counts at all (quality falls to 0 there)
const STEPS: [number, number][] = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]];
const SIDES: [number, number][] = [[1, 0], [-1, 0], [0, 1], [0, -1]];
const KEYS: SceneKey[] = [
  { k: "space", label: "Chop / strike / hook / reel" },
  { k: "a", label: "Axe left (A/D) · combo left/right" },
  { k: "r", label: "Run on / off" },
];
const FISH_KEYS: SceneKey[] = [
  { k: "space", label: "Hook it on the bite · Reel" },
  { k: "arrowleft", label: "Combo: left / right (or A / D)" },
];
const HOW_TO = (
  <>
    <p><b>Click</b> to walk. Click a tree, a rock, the water, a person or a station and you walk up to it and get to work. You keep
      working slowly by yourself; the keys are much faster.</p>
    <p><b>Trees:</b> mash <b>Space</b> to chop. Each chop wears the spot you hit (the bars on the trunk): move the axe with <b>A</b> / <b>D</b>
      to a fresh spot for full strength.</p>
    <p><b>Rocks:</b> mash <b>Space</b> to strike. A crit slows the world and runs a bar: press <b>Space</b> once as the marker crosses the middle (gold hits hardest).</p>
    <p><b>Fishing:</b> click the water, wait for the bite (<b>!</b>), press <b>Space</b> to hook it, then play its combo: <b>←</b> / <b>→</b>
      (or A / D) and <b>Space</b> to reel, before the time runs out.</p>
    <p>Hits can <b>crit</b> (luck). In the <b>quarry</b>, bank your pack at the <b>minecart</b>. <b>R</b> runs.</p>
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
  nodeAt: Map<string, number>; // per node: when its own down_for was read (a hit refreshes only the node it hit)
  pos: [number, number]; // the tile you are on (the last one reached): what the server is told you stand on
  x: number; // where you are drawn, in tiles (the centre of a tile when standing): glides along the path
  y: number;
  moving: boolean;
  dist: number; // tiles walked (drives the walk cycle)
  lastFrame: number;
  facing: [number, number];
  path: [number, number][]; // the tiles still to walk, in order
  then: [number, number] | null; // work on this when the path ends
  run: boolean;
  work: { at: [number, number]; kind: "tree" | "rock" | "fish"; nextAt: number } | null; // what you are working (nextAt: the auto-swing)
  rules: Rules;
  spot: number; // foraging: where the axe is on the trunk
  spotUntil: number; // the axe is moving to its new spot until then
  queue: { q: number; bar: boolean }[]; // key hits waiting their turn (a bar press carries its quality), under the server's hits-per-second cap
  lastSent: number;
  bar: { start: number; center: number; hit?: { at: number; center: number; q: number; t: number } }; // mining: the marker's sweep started at, where the window's centre is (0..1)
  focus: { at: [number, number]; start: number; end: number; scored: boolean } | null; // mining: a crit is playing (end = Infinity until the bar press lands)
  combo: Combo | null;
  parts: { x: number; y: number; vx: number; vy: number; at: number; color: string; size: number }[]; // chips, sparks, splashes
  squash: { x: number; y: number; at: number; crit: boolean } | null;
  shakeAt: number;
  cam: [number, number] | null; // the camera's top-left in pixels (eases after you; null: snap)
  camAt: number;
  mark: { x: number; y: number; at: number; act: boolean } | null; // where you clicked (a little cross)
  busy: boolean;
  pops: Pop[];
  hover: [number, number] | null;
  swirls: Set<string>;
  steps: number; // tiles walked (which foot leads)
  actedAt: number; // the last harvest swing (the swing pose)
  swingAt: [number, number]; // the tile that swing hit (the tool is drawn there)
  swingSkill: string; // the skill that swing was for (picks the tool drawn in hand)
  line: { at: [number, number]; biteAt: number; until: number } | null; // a quick cast in the water (performance.now() times)
}

const k = (x: number, y: number) => `${x},${y}`;
/** Where you stood, so coming back from another page (the fishing fight) puts you back on the same tile. */
let lastSpot: { map: string; pos: [number, number] } | null = null;

export function World({ active = true, mouse = false, onBanked, onLoggedOut }: { active?: boolean; mouse?: boolean; onBanked: () => void; onLoggedOut: () => void }) {
  // `mouse`: a menu drawer is open beside the island: it keeps drawing and answers clicks (walk, talk, chop), but its keys rest
  const { lowEffects } = useSettings();
  const [legend, setLegend] = useState<Legend | null>(null);
  const [title, setTitle] = useState("Exploring");
  const [note, setNoteRaw] = useState<{ text: string; bad?: boolean } | null>(null); // (only the loading screen shows it; everything else is a toast)
  const toast = useToasts();
  const setNote = (n: { text: string; bad?: boolean } | null) => { setNoteRaw(n); if (n) toast.say(n.text, n.bad ? "bad" : "info"); };
  const [toolFor, setToolFor] = useState<{ focus: string | null } | null>(null); // Coco's window: a skill you hold no tool for (or talking to her: focus null)
  const [talk, setTalk] = useState<{ name: string; lines: string[]; i: number; portrait: string; coco: boolean } | null>(null);
  const [soon, setSoon] = useState<string | null>(null);
  const [fishing, setFishing] = useState<"" | "waiting" | "bite" | "combo">("");
  const [combo, setCombo] = useState<Combo | null>(null);
  const [cave, setCave] = useState<CaveView | null>(null);
  const [tools, setTools] = useState<ToolSlot[]>([]);
  const toolsRef = useRef<ToolSlot[]>([]); // (the frame loop keeps the first render's closures, so it reads this)
  toolsRef.current = tools;
  // things that fade out before they go (a card, the bite banner, a note)
  const [talkShown, talkLeaving] = useFade(talk);
  const [soonShown, soonLeaving] = useFade(soon);
  const [biteShown, biteLeaving] = useFade(fishing === "bite" ? "bite" : null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const host = useRef<HTMLDivElement>(null);
  const on = useRef(active); // (the frame loop reads it: a page open over the island stops walking and drawing)
  on.current = active || mouse;
  const mounted = useRef(false);
  useEffect(() => {
    if (!mounted.current) { mounted.current = true; return; } // (the first load is the legend effect's)
    if (active) {
      // back on the island: catch up on what changed meanwhile (a sail, a fight's catch, things that grew back)
      get<VisitView>("/world/visit").then(show).catch((e) => (e instanceof LoggedOut ? onLoggedOut() : enter("hub")));
    } else { g.current.work = null; g.current.then = null; } // (a page over the island: you stop what you were doing)
  }, [active]);
  const low = useRef(lowEffects);
  low.current = lowEffects;
  const g = useRef<Game>({
    visit: null, ground: new Map(), objects: new Map(), nodes: new Map(), nodesAt: 0, nodeAt: new Map(), pos: [0, 0], x: 0.5, y: 0.5, moving: false, dist: 0, lastFrame: 0, run: true, work: null, rules: { auto_swing: 1.5, min_gap: 0.12, spots: { count: 3, wear_per_hit: 0.18, min_fresh: 0.15, recover: 0.25 }, bar: { good: 0.5, perfect: 0.85 } },
    spot: 1, spotUntil: 0, queue: [], lastSent: 0, bar: { start: 0, center: 0.5 }, focus: null, combo: null, parts: [], squash: null, shakeAt: 0, cam: null, camAt: 0,
    mark: null,
    facing: [0, 1], path: [], then: null, busy: false, pops: [], hover: null,
    swirls: new Set(), line: null, steps: 0, actedAt: 0, swingAt: [0, 0], swingSkill: "",
  });
  const fishingRef = useRef<"" | "waiting" | "bite" | "combo">("");
  fishingRef.current = fishing;
  const modal = useRef(false); // a talk or station card is open (read by the frame loop, which keeps the first render's closures)
  modal.current = !!talk || !!soon;

  const fail = (e: unknown) => {
    if (e instanceof LoggedOut) return onLoggedOut();
    setNote({ text: (e as Error).message, bad: true });
  };

  const show = (v: VisitView) => {
    const s = g.current;
    const same = !!s.visit && s.visit.map.id + s.visit.wild === v.map.id + v.wild; // (a refresh of the map you are on: stay put)
    s.visit = v;
    s.nodes = new Map(v.nodes.map((n) => [k(n.x, n.y), n]));
    s.nodesAt = performance.now();
    s.nodeAt = new Map(v.nodes.map((n) => [k(n.x, n.y), s.nodesAt]));
    s.swirls = new Set(v.swirls.map(([x, y]) => k(x, y)));
    if (v.rules) s.rules = v.rules;
    setCave(v.cave);
    if (v.tools) setTools(v.tools);
    setTitle(v.map.name || (v.wild ? "The wilds" : "Exploring"));
    if (same) return;
    const back = lastSpot && lastSpot.map === v.map.id + v.wild && walkable(...lastSpot.pos) ? lastSpot.pos : v.spawn;
    s.pos = [...back];
    s.cam = null; // (a new map: the camera snaps)
    s.work = null;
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
  const endLine = () => {
    const s = g.current;
    s.line = null;
    s.combo = null;
    setCombo(null);
    setFishing("");
    if (s.work?.kind === "fish") s.work.nextAt = performance.now() + 900; // (fishing goes on: the next cast in a moment)
  };
  /** Space on the bite: the fish is on, its combo shows. */
  const hookLine = async () => {
    const s = g.current;
    if (!s.line || s.busy || s.combo) return;
    s.busy = true;
    try {
      const r = await post<{ combo: string[]; slack: number; seconds: number }>("/world/hook");
      const c: Combo = { steps: r.combo, i: 0, presses: [], until: performance.now() + r.seconds * 1000, seconds: r.seconds, slack: r.slack };
      s.combo = c;
      setCombo({ ...c });
      setFishing("combo");
    } catch (e) {
      endLine();
      if (e instanceof GameError) setNote({ text: e.message, bad: true });
      else fail(e);
    } finally {
      s.busy = false;
    }
  };
  /** A press in the combo: right moves on, wrong spends slack (a ❓ is taken as right here: the server knows its truth). */
  const comboPress = (press: string) => {
    const s = g.current;
    const c = s.combo;
    if (!c || c.i >= c.steps.length) return;
    c.presses.push(press);
    const want = c.steps[c.i];
    if (want === "?" || want === press) c.i += 1;
    else c.slack -= 1;
    setCombo({ ...c });
    if (c.i >= c.steps.length || c.slack < 0) landLine();
  };
  const landLine = async () => {
    const s = g.current;
    const c = s.combo;
    if (!c || !s.line) return;
    const at = s.line.at;
    s.combo = null; // (no more presses)
    try {
      const r = await post<{ catch: CatchView }>("/world/land", { presses: c.presses });
      const got = r.catch;
      toast.gain(got.fish.id ?? got.fish.name, got.fish.name, got.fish.quantity);
      got.haul.filter((h) => h.name !== got.fish.name).forEach((h) => toast.gain(h.id ?? h.name, h.name, h.quantity));
      if (got.bits) toast.gain("bits", "Bits", got.bits);
      got.notes.forEach((n) => toast.say(n, "rare"));
      sfx(got.notes.length ? "rare" : "loot");
      burst(at, "#9ad1ff", 10);
      onBanked();
    } catch (e) {
      if (e instanceof GameError) toast.say(e.message, "bad");
      else fail(e);
    } finally {
      endLine();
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
  /** A straight walk from (ax, ay) to (bx, by), in tile units, touches only walkable tiles (with a body's width, so no corner clipping). */
  const clear = (ax: number, ay: number, bx: number, by: number) => {
    const n = Math.ceil(Math.hypot(bx - ax, by - ay) * 6), r = 0.3;
    for (let i = 0; i <= n; i++) {
      const x = ax + ((bx - ax) * i) / Math.max(1, n), y = ay + ((by - ay) * i) / Math.max(1, n);
      for (const [ox, oy] of [[-r, -r], [r, -r], [-r, r], [r, r]]) if (!walkable(Math.floor(x + ox), Math.floor(y + oy))) return false;
    }
    return true;
  };
  /** A broken rock you can walk on (until its timer runs out: then it has grown back; -1 = never, cave rock). */
  /** Seconds since this node's own down_for was read (a hit on one rock must not restart the others' timers). */
  const sinceRead = (n: NodeView) => (performance.now() - (g.current.nodeAt.get(k(n.x, n.y)) ?? g.current.nodesAt)) / 1000;
  /** Nodes whose timer ran out have grown back: full hp again, not the stale hp 0 the server last sent. */
  const regrow = () => {
    const s = g.current;
    for (const [key, n] of s.nodes) {
      if (n.down_for > 0 && sinceRead(n) >= n.down_for) s.nodes.set(key, { ...n, hp: n.max_hp, gone: false, down_for: 0, fresh: n.fresh.map(() => 1) });
    }
  };
  const rubble = (n: NodeView | undefined) => !!n?.gone && (n.down_for < 0 || sinceRead(n) < n.down_for);
  const actionable = (x: number, y: number) => {
    const s = g.current;
    if (!inside(x, y)) return false;
    const o = s.objects.get(s.visit!.map.objects[y][x]);
    if (rubble(s.nodes.get(k(x, y)))) return false;
    return !!(o?.opens || o?.skill || s.ground.get(s.visit!.map.ground[y][x])?.fish);
  };

  /** The cheapest walk (8 directions, diagonals never cut a corner) from where you are to one of `goals`. null: no way there. */
  const route = (goals: [number, number][]): [number, number][] | null => {
    const s = g.current;
    const want = new Set(goals.filter((t) => walkable(...t)).map((t) => k(...t)));
    if (!want.size) return null;
    if (want.has(k(...s.pos))) return [];
    const cost = new Map<string, number>([[k(...s.pos), 0]]);
    const prev = new Map<string, string>();
    const open: [number, string, number, number][] = [[0, k(...s.pos), ...s.pos]]; // (a small map: a sorted list is plenty)
    while (open.length) {
      const [c, key, x, y] = open.shift()!;
      if (c > (cost.get(key) ?? Infinity)) continue;
      if (want.has(key)) {
        const out: [number, number][] = [];
        for (let at: string | undefined = key; at && at !== k(...s.pos); at = prev.get(at)) out.unshift(at.split(",").map(Number) as [number, number]);
        return out;
      }
      for (const [dx, dy] of STEPS) {
        const nx = x + dx, ny = y + dy;
        if (!walkable(nx, ny) || (dx && dy && (!walkable(x + dx, y) || !walkable(x, y + dy)))) continue;
        const nc = c + (dx && dy ? 1.414 : 1), nk = k(nx, ny);
        if (nc >= (cost.get(nk) ?? Infinity)) continue;
        cost.set(nk, nc);
        prev.set(nk, key);
        let i = open.length;
        while (i > 0 && open[i - 1][0] > nc) i--;
        open.splice(i, 0, [nc, nk, nx, ny]);
      }
    }
    return null;
  };

  /** Arrived next to something: face it and start on it (work repeats by itself; stations, people and the dock open once). */
  const start = (t: [number, number]) => {
    const s = g.current;
    s.facing = [Math.sign(t[0] - s.pos[0]), Math.sign(t[1] - s.pos[1])];
    const node = s.nodes.get(k(...t));
    const m = s.visit!.map;
    if (node && !node.gone) {
      s.work = { at: t, kind: node.kind === "rock" || node.kind === "ore" ? "rock" : "tree", nextAt: performance.now() + s.rules.auto_swing * 1000 };
      s.bar = { start: performance.now(), center: 0.3 + Math.random() * 0.4 };
      s.spot = Math.floor(s.rules.spots.count / 2);
    }
    else if (s.ground.get(m.ground[t[1]][t[0]])?.fish && s.objects.get(m.objects[t[1]][t[0]])?.walk) s.work = { at: t, kind: "fish", nextAt: performance.now() };
    else act(t);
  };

  /** Stop what you are doing (a new click, a panel opening). */
  const stop = () => {
    const s = g.current;
    s.work = null;
    s.then = null;
    s.queue = [];
    if (s.line) endLine();
  };

  // ---- acting ----
  const act = async (target: [number, number], quality = 0, bar = false) => {
    const s = g.current;
    const now = performance.now();
    if (s.busy || modal.current) return;
    s.busy = true;
    // Only a swing at something harvestable (a live tree or rock, or water to fish) plays the swing pose, with that skill's tool in hand;
    // talking, stations and doors don't.
    const tNode = s.nodes.get(k(target[0], target[1]));
    const tObj = s.objects.get(s.visit!.map.objects[target[1]][target[0]]);
    const tFish = !!s.ground.get(s.visit!.map.ground[target[1]][target[0]])?.fish && !!tObj?.walk;
    if ((tNode && !tNode.gone && !(tNode.down_for > 0)) || tFish) {
      s.actedAt = now;
      s.swingAt = target;
      s.swingSkill = tFish ? "fishing" : tObj?.skill ?? (tNode?.kind === "tree" ? "foraging" : "mining");
    }
    s.lastSent = now;
    // The swing feels instant: a strike on a live tree or rock squashes, chips and sounds NOW, before the server answers. The server
    // still decides everything (damage, crit, loot); the reply only adds the crit extras and the numbers.
    const before = s.nodes.get(k(target[0], target[1]));
    const instant = !!s.work && s.work.kind !== "fish" && !!before && !before.gone && !(before.down_for > 0);
    const rockAt = s.objects.get(s.visit!.map.objects[target[1]][target[0]])?.skill === "mining";
    // A rock strike plays its bar sound, pitched a little at random each time so a run of them doesn't sound copied.
    const cue = rockAt && bar ? barSfx(quality) : undefined;
    const rock = cue ? { name: cue, rate: 0.94 + Math.random() * 0.12 } : undefined;
    if (instant) hitFx(target, false, rockAt, true, rock);
    try {
      const r = await post<ActView>("/world/act", { pos: s.pos, target, quality, spot: s.spot, bar });
      if (s.work && s.work.kind !== "fish") {
        s.work.nextAt = performance.now() + s.rules.auto_swing * 1000; // (the slow auto-swing waits a full beat after any hit)
        const n = r.node;
        if (r.reward || r.kind !== "hit" || !n || n.gone || n.down_for > 0 || r.mined?.collapsed) { s.work = null; s.queue = []; } // done: it fell
      }
      if (r.kind === "hit" && !(instant && !r.crit)) hitFx(target, r.crit, rockAt, !instant, rock); // (already played on swing, unless it turned out a crit)
      if (r.node) {
        const n = r.node;
        const block = n.span === 2 && n.ax !== undefined && n.ay !== undefined // (a 2x2 node: all four tiles share its hp)
          ? [[n.ax, n.ay], [n.ax + 1, n.ay], [n.ax, n.ay + 1], [n.ax + 1, n.ay + 1]] : [[n.x, n.y]];
        for (const [bx, by] of block) {
          s.nodes.set(k(bx, by), { ...n, x: bx, y: by });
          s.nodeAt.set(k(bx, by), performance.now());
        }
        if (r.crit && rockAt && !r.mined?.collapsed && !n.gone) { // the server opened a bar: lead-in, then the marker
          const lead = low.current ? 0 : LEAD_MS;
          s.focus = { at: target, start: performance.now(), end: Infinity, scored: false };
          s.bar = { start: performance.now() + lead, center: 0.3 + Math.random() * 0.4 };
          s.queue = [];
        }
        if (n.gone) s.focus = null;
      }
      if (r.kind === "hit" && r.damage && r.crit) s.pops.push({ x: target[0], y: target[1], text: `CRIT ${r.damage}!`, color: "#ffd84a", at: performance.now() });
      if (r.reward) reward(r.reward);
      if (r.kind === "cast" && r.line) {
        const biteAt = performance.now() + r.line.bite_in * 1000;
        s.line = { at: target, biteAt, until: biteAt + r.line.window * 1000 };
        setFishing("waiting");
        setNote(null);
      }
      if (r.swirls) s.swirls = new Set(r.swirls.map(([x, y]) => k(x, y)));
      if (r.cave) setCave(r.cave);
      if (r.mined) mined(r.mined);
      if (r.banked) banked(r.banked);
      if (r.visit) show(r.visit);
      if (r.kind === "open") opened(r);
    } catch (e) {
      if (s.work && s.work.kind !== "fish" && e instanceof GameError && e.message.startsWith("Easy there")) { /* (just early: carry on) */ }
      else {
        s.work = null;
        if (e instanceof GameError && e.noTool) { setToolFor({ focus: e.noTool }); setNote(null); }
        else if (e instanceof GameError) setNote({ text: e.message, bad: true });
        else fail(e);
      }
    } finally {
      s.busy = false;
    }
  };

  /** The feel of a hit: the node squashes, chips (wood) or sparks (rock) fly, a crit flashes and shakes the view. */
  const burst = (at: [number, number], color: string, n: number) => {
    const s = g.current;
    if (low.current) return;
    for (let i = 0; i < n; i++) {
      const a = Math.random() * Math.PI * 2, v = 60 + Math.random() * 120;
      s.parts.push({ x: (at[0] + 0.5) * TILE, y: (at[1] + 0.4) * TILE, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 120, at: performance.now(), color, size: 2 + Math.random() * 3 });
    }
  };
  /** The sound for a rock strike, by how well it landed on the bar: perfect in the gold centre, good inside the bar, missed outside. */
  const barSfx = (q: number): Sfx => {
    const bar = g.current.rules.bar;
    return q >= bar.perfect ? "perfect" : q >= bar.good ? "good" : "missed";
  };

  /** `sound` is false when the swing already played its sound the instant it started (see act). `bar` is the rock's bar sound and its pitch. */
  const hitFx = (at: [number, number], crit: boolean, rock: boolean, sound = true, bar?: { name: Sfx; rate: number }) => {
    const s = g.current;
    s.squash = { x: at[0], y: at[1], at: performance.now(), crit };
    // Every strike plays the same base hit (the axe bite, pitched a little at random); a rock also layers its bar sound over it.
    if (sound) { sfx("chop", 0.94 + Math.random() * 0.12); if (rock && bar) sfx(bar.name, bar.rate); }
    burst(at, rock ? (crit ? "#ffd84a" : "#c9c4d0") : (crit ? "#ffd84a" : "#a0713f"), crit ? 18 : 7);
    if (crit) s.shakeAt = performance.now();
  };

  const reward = (r: Reward) => {
    r.items.forEach((i) => toast.gain(i.id, i.name, i.quantity));
    if (r.bits) toast.gain("bits", "Bits", r.bits);
    r.notes.forEach((n) => toast.say(n, "rare"));
    sfx(r.notes.length ? "rare" : "loot");
    onBanked();
  };

  const mined = (m: NonNullable<ActView["mined"]>) => {
    if (m.collapsed) {
      sfx("crash");
      toast.say(`The roof came down!${m.lost.length ? ` Lost ${m.lost.map((l) => `${l.name} ×${l.quantity}`).join(", ")}.` : ""}`, "bad");
      return;
    }
    if (m.lifeline) toast.say("The reactor held the roof (Lifeline): you dropped some of the pack.", "rare");
    m.found.forEach((f) => toast.gain(f.id, f.name, f.quantity));
  };

  const banked = (b: NonNullable<ActView["banked"]>) => {
    if (b.outcome === "collapse") toast.say("Dug out of the rubble", "bad");
    b.items.forEach((i) => toast.gain(i.id, i.name, i.quantity));
    b.notes.forEach((n) => toast.say(n, "rare"));
    onBanked();
  };

  const opened = (r: ActView) => {
    const v = g.current.visit!;
    g.current.work = null; // (a swirl, a station, a person: whatever opens, you stop)
    if (r.opens === "npc" && r.npc) setTalk({ name: r.npc.name, lines: r.npc.lines, i: 0, portrait: `npc_${r.npc.id}`, coco: r.npc.id === "coco" });
    else if (r.opens === "dock") go("map"); // the sea map: sail from here
    else if (r.opens.startsWith("wild:")) enter(r.opens);
    else if (r.opens === "exit") enter("hub", `wild:${v.wild}`);
    else if (r.opens === "swirl") go("fishing");
    else if (r.opens === "cave") enter("cave");
    else if (r.opens === "ladder_down" || r.opens === "ladder_up" || r.opens === "bank") { /* done on the server: r.visit, r.banked */ }
    else setSoon(r.opens);
  };

  const [running, setRunning] = useState(true);
  const toggleRun = () => { g.current.run = !g.current.run; setRunning(g.current.run); };
  /** Space (or a click on what you work): chop, strike the bar, hook the bite, or reel in the combo. */
  const primary = () => {
    const s = g.current;
    if (s.combo) return comboPress("reel");
    if (s.line) return void hookLine();
    const w = s.work;
    if (!w || w.kind === "fish" || s.path.length) return;
    const now = performance.now();
    const f = s.focus;
    if (w.kind === "rock" && f) { // a crit is playing: nothing counts in the lead-in; the first press after it scores the bar
      if (f.scored || now < s.bar.start) return;
      const at = barPos(now);
      const quality = Math.max(0, 1 - Math.abs(at - s.bar.center) / BAR_HALF);
      s.bar.hit = { at, center: s.bar.center, q: quality, t: now };
      f.scored = true;
      f.end = now + HIT_MS;
      s.queue = [{ q: quality, bar: true }]; // (this press goes next, ahead of any plain ones)
      return;
    }
    if (s.queue.length < QUEUE_MAX) s.queue.push({ q: 0, bar: false });
  };
  /** A / D (or the arrows): the axe across the trunk, or left / right in the combo. */
  const side = (dir: -1 | 1) => {
    const s = g.current;
    if (s.combo) return comboPress(dir < 0 ? "left" : "right");
    if (s.work?.kind !== "tree") return;
    const n = s.rules.spots.count;
    const next = (s.spot + dir + n) % n; // wraps, so the carousel always has a spot either side
    if (next !== s.spot) { s.spot = next; s.spotUntil = performance.now() + 220; s.queue = []; }
  };
  /** How long ago something happened, on the world's clock: while a crit plays the world runs at QTE_TIME (not on Low effects). */
  const worldAge = (at: number, now: number) => {
    const f = g.current.focus;
    if (!f || low.current) return now - at;
    const slowed = Math.max(0, Math.min(now, f.end) - Math.max(at, f.start));
    return now - at - slowed * (1 - QTE_TIME);
  };
  const barPos = (now: number) => { // the marker: across and back, 0..1 (at the same speed, slow or not)
    const s = g.current;
    const t = (((now - s.bar.start) % BAR_MS) + BAR_MS) % BAR_MS / BAR_MS;
    return t < 0.5 ? t * 2 : 2 - t * 2;
  };
  useKeys("World", [
    { keys: ["space"], label: "Chop / strike / hook / reel", run: primary },
    { keys: ["a", "arrowleft"], label: "Axe left / combo left", run: () => side(-1) },
    { keys: ["d", "arrowright"], label: "Axe right / combo right", run: () => side(1) },
    { keys: ["r"], label: "Run on / off", run: toggleRun },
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
        if (!s.combo && now >= s.line.until) { endLine(); toast.say("It got away."); }
        else if (!s.combo && now >= s.line.biteAt && fishingRef.current === "waiting") setFishing("bite");
      }
      const dt = Math.min(0.05, (now - (s.lastFrame || now)) / 1000); // (a long pause, a hidden tab: never one huge jump)
      s.lastFrame = now;
      // walk: glide along the path at a steady speed, straight on from tile to tile (the leftover distance carries over, no stops)
      let budget = (s.run ? RUN : WALK) * dt;
      s.moving = false;
      while (budget > 0 && s.path.length) {
        // free movement: head straight for the furthest tile of the path in a clear line (off the grid), landing on the last one
        while (s.path.length > 1 && clear(s.x, s.y, s.path[1][0] + 0.5, s.path[1][1] + 0.5)) s.path.shift();
        const [nx, ny] = s.path[0];
        if (!walkable(nx, ny)) { s.path = []; s.then = null; break; } // (something grew back in the way)
        const dx = nx + 0.5 - s.x, dy = ny + 0.5 - s.y, d = Math.hypot(dx, dy);
        s.moving = true;
        if (d > 0.001) s.facing = Math.abs(dx) > Math.abs(dy) + 0.01 ? [Math.sign(dx), 0] : [0, Math.sign(dy)];
        if (d <= budget) {
          s.x = nx + 0.5;
          s.y = ny + 0.5;
          s.pos = [nx, ny];
          s.path.shift();
          budget -= d;
          s.dist += d;
        } else {
          s.x += (dx / d) * budget;
          s.y += (dy / d) * budget;
          if (walkable(Math.floor(s.x), Math.floor(s.y))) s.pos = [Math.floor(s.x), Math.floor(s.y)]; // (the tile you stand in, mid-glide)
          s.dist += budget;
          budget = 0;
        }
      }
      if (!s.path.length && s.then) {
        const t = s.then;
        s.then = null;
        if (Math.abs(t[0] - s.pos[0]) + Math.abs(t[1] - s.pos[1]) === 1) start(t);
      }
      // work: key hits first (under the server's cap), else the slow auto-swing; fishing casts again by itself
      const w = s.work;
      if (w && !s.path.length && !s.busy && !modal.current) {
        if (w.kind !== "fish") {
          const ready = now - s.lastSent >= s.rules.min_gap * 1000 * 1.05 && now >= s.spotUntil;
          if (ready && s.queue.length) { const e = s.queue.shift()!; act(w.at, e.q, e.bar); }
          else if (ready && now >= w.nextAt) act(w.at, 0);
        } else if (!s.line && now >= w.nextAt) {
          w.nextAt = now + 60_000; // (until this cast ends: then the next is scheduled)
          act(w.at);
        }
      }
      if (s.combo && now >= s.combo.until) landLine(); // (out of time: the server says so)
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
    // the player's box (a tile), on whole pixels so it never shimmers against the tiles
    const px = Math.round(s.x * TILE - TILE / 2), py = Math.round(s.y * TILE - TILE / 2);
    // the camera eases after you (it never jerks), held inside the map when the map is bigger than the view
    const clamp = (v: number, size: number, view: number) => (size <= view ? (size - view) / 2 : Math.max(0, Math.min(size - view, v)));
    const want: [number, number] = [clamp(px + TILE / 2 - W / 2, m.width * TILE, W), clamp(py + TILE / 2 - H / 2, m.height * TILE, H)];
    const dtCam = Math.min(0.05, (now - (s.camAt || now)) / 1000);
    s.camAt = now;
    if (!s.cam || low.current) s.cam = want;
    else {
      const ease = 1 - Math.exp(-dtCam * 9);
      s.cam = [s.cam[0] + (want[0] - s.cam[0]) * ease, s.cam[1] + (want[1] - s.cam[1]) * ease];
    }
    const shake = !low.current && now - s.shakeAt < 260 ? (1 - (now - s.shakeAt) / 260) * 6 : 0; // a crit shakes the view
    const cx = Math.round(s.cam[0] + (Math.random() - 0.5) * shake), cy = Math.round(s.cam[1] + (Math.random() - 0.5) * shake);
    // a crit's camera: eases in toward the node during the lead-in, holds, then eases back out after the press (none on Low effects)
    let amt = 0;
    const foc = s.focus;
    if (foc) {
      if (!foc.scored && now > s.bar.start + BAR_GIVE_UP) foc.end = now; // nobody pressed: close the bar
      amt = low.current ? 0 : Math.min(ease((now - foc.start) / LEAD_MS), 1 - ease((now - foc.end) / OUT_MS));
      if (now - foc.end > OUT_MS) s.focus = null;
    }
    ctx.save();
    if (amt > 0 && foc) {
      const fx = (foc.at[0] + 0.5) * TILE - cx, fy = (foc.at[1] + 0.5) * TILE - cy, z = 1 + ZOOM * amt;
      ctx.translate(fx + (W / 2 - fx) * amt, fy + (H / 2 - fy) * amt); // (the node drifts toward the middle as the view closes in)
      ctx.scale(z, z);
      ctx.translate(-fx, -fy);
    }
    const x0 = Math.max(0, Math.floor(cx / TILE)), y0 = Math.max(0, Math.floor(cy / TILE));
    const x1 = Math.min(m.width - 1, Math.ceil((cx + W) / TILE)), y1 = Math.min(m.height - 1, Math.ceil((cy + H) / TILE));
    regrow();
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
        if (node && !node.gone && node.down_for > 0) { // a stump while it grows back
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
        const ox = 0;
        const big = node?.span === 2; // a 2x2 node: drawn once, from its top-left tile, at double size
        if (big && (x !== node!.ax || y !== node!.ay)) continue;
        const z = big ? 2 : 1;
        const sqHere = s.squash && (big ? s.squash.x >= x && s.squash.x <= x + 1 && s.squash.y >= y && s.squash.y <= y + 1 : s.squash.x === x && s.squash.y === y);
        const sq = sqHere && !low.current ? worldAge(s.squash!.at, now) / 180 : 1; // (0..1: a hit just landed)
        if (node?.rare) {
          const pulse = low.current ? 0.6 : 0.45 + 0.25 * Math.sin(now / 300);
          ctx.fillStyle = `rgba(255, 220, 90, ${pulse})`;
          ctx.beginPath();
          ctx.arc(sx + TILE * z / 2, sy + TILE * z / 2, TILE * 0.55 * z, 0, Math.PI * 2);
          ctx.fill();
        }
        const obj = s.objects.get(m.objects[y][x]);
        if (obj?.opens === "npc" && m.npcs[k(x, y)]) continue; // (drawn as a character below)
        if (sq < 1) { // squash and spring back (a crit squashes harder)
          const amt = (s.squash!.crit ? 0.22 : 0.12) * Math.sin(sq * Math.PI) * (1 - sq);
          ctx.save();
          ctx.translate(sx + TILE * z / 2, sy + TILE * z);
          ctx.scale(1 + amt, 1 - amt);
          drawTile(ctx, obj, -TILE * z / 2, -TILE * z, TILE * z);
          ctx.restore();
          if (s.squash!.crit && sq < 0.5) { ctx.fillStyle = `rgba(255, 240, 180, ${0.5 * (1 - sq * 2)})`; ctx.fillRect(sx, sy, TILE * z, TILE * z); }
        } else drawTile(ctx, obj, sx + ox, sy, TILE * z);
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
    // chips and sparks: a little gravity, then gone
    s.parts = s.parts.filter((pt) => worldAge(pt.at, now) < 700);
    for (const pt of s.parts) {
      const t = worldAge(pt.at, now) / 1000;
      ctx.globalAlpha = 1 - worldAge(pt.at, now) / 700;
      ctx.fillStyle = pt.color;
      ctx.fillRect(pt.x + pt.vx * t - cx, pt.y + pt.vy * t + 420 * t * t - cy, pt.size, pt.size);
    }
    ctx.globalAlpha = 1;
    // where you clicked: a small cross (yellow: walk there, red: do something there) that fades
    if (s.mark && now - s.mark.at < 600) {
      const a = 1 - (now - s.mark.at) / 600, mx = s.mark.x * TILE - cx + TILE / 2, my = s.mark.y * TILE - cy + TILE / 2, r = 6 + (1 - a) * 4;
      ctx.strokeStyle = s.mark.act ? `rgba(240, 90, 80, ${a})` : `rgba(255, 216, 74, ${a})`;
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.moveTo(mx - r, my - r); ctx.lineTo(mx + r, my + r);
      ctx.moveTo(mx + r, my - r); ctx.lineTo(mx - r, my + r);
      ctx.stroke();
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
    // the tool you hold for that skill, striking the node itself (not the player)
    if (now - s.actedAt < 220) {
      const held = toolsRef.current.find((t) => t.skill === s.swingSkill)?.tool;
      const url = held && artUrl(held.art);
      if (url) {
        let img = toolImgs.get(url);
        if (!img) { img = new Image(); img.src = url; toolImgs.set(url, img); }
        if (img.complete && img.naturalWidth) {
          const sz = TILE * 0.8, t = (now - s.actedAt) / 220, [fx] = s.facing;
          ctx.save();
          ctx.translate(s.swingAt[0] * TILE - cx + TILE / 2 - (fx || 1) * TILE * 0.2, s.swingAt[1] * TILE - cy + TILE * 0.4);
          ctx.rotate((fx > 0 ? 1 : -1) * (-0.8 + t * 1.6)); // (a chop through the arc, toward the node)
          ctx.drawImage(img, -sz / 2, -sz / 2, sz, sz);
          ctx.restore();
        }
      }
    }
    // what you are working (drawn over the people, so the player never hides it): the trunk's spots (foraging) or the timing bar (mining)
    const w = s.work;
    if (w && w.kind !== "fish" && !s.path.length) {
      const nx = w.at[0] * TILE - cx, ny = w.at[1] * TILE - cy;
      const node = s.nodes.get(k(...w.at));
      if (w.kind === "tree" && node) {
        // a carousel: the spot the axe is on is the big bar in the centre, its neighbours are small bars either side (A / D moves along)
        const n = s.rules.spots.count, span = TILE * 2, mid = nx + TILE / 2, by = ny + TILE + 6;
        const healed = sinceRead(node) * s.rules.spots.recover;
        const drawSpot = (i: number, bx: number, bw: number, bh: number) => {
          const fresh = Math.min(1, (node.fresh?.[i] ?? 1) + healed);
          const y = by + (14 - bh) / 2;
          ctx.fillStyle = "rgba(0,0,0,0.7)";
          ctx.fillRect(bx + 1, y, bw - 2, bh);
          ctx.fillStyle = fresh > 0.6 ? "#7cc65e" : fresh > 0.3 ? "#f2b705" : "#e2574c";
          ctx.fillRect(bx + 3, y + 2, (bw - 6) * fresh, bh - 4);
          if (i === s.spot) { // the axe is here
            ctx.fillStyle = now < s.spotUntil ? "rgba(255,255,255,0.5)" : "#ffffff";
            ctx.strokeStyle = ctx.fillStyle;
            ctx.lineWidth = 2;
            ctx.strokeRect(bx, by - 1, bw, 16);
            ctx.beginPath();
            ctx.moveTo(bx + bw / 2 - 8, by + 28); ctx.lineTo(bx + bw / 2 + 8, by + 28); ctx.lineTo(bx + bw / 2, by + 18);
            ctx.fill();
          }
        };
        drawSpot(s.spot, mid - span / 2, span, 14);
        const small = TILE * 0.5, gap = 10;
        for (const d of n > 1 ? [-1, 1] : []) { // always the two neighbours (wrapping), so three bars show at all times
          const i = (s.spot + d + n) % n;
          drawSpot(i, d < 0 ? mid - span / 2 - gap - small : mid + span / 2 + gap, small, 8);
        }
      } else if (w.kind === "rock" && ((s.focus && !s.focus.scored && now >= s.bar.start) || (s.bar.hit && now - s.bar.hit.t < HIT_MS))) {
        const open = !!s.focus && !s.focus.scored; // (the bar shows only once a crit's lead-in is over, and for a moment after the press)
        const zoom = open ? 1.3 : 1;
        const hit = s.bar.hit && now - s.bar.hit.t < HIT_MS ? s.bar.hit : null; // the impact frames of the last strike
        const kick = hit ? 1 - (now - hit.t) / HIT_MS : 0;
        const grade = !hit ? "" : hit.q >= s.rules.bar.perfect ? "PERFECT!" : hit.q >= s.rules.bar.good ? "Good" : "Miss";
        const hitColor = grade === "PERFECT!" ? "#ffd84a" : grade === "Good" ? "#5cc56a" : "#e2574c";
        const jolt = hit && !low.current ? (Math.random() - 0.5) * 10 * kick : 0; // the bar shakes on impact
        const bw = TILE * 4 * zoom, bh = 26 * zoom, bx = nx + TILE / 2 - bw / 2 + jolt, by = ny - 44 - (bh - 26) + (hit && !low.current ? (Math.random() - 0.5) * 6 * kick : 0);
        const c = hit ? hit.center : s.bar.center;
        ctx.fillStyle = "rgba(0,0,0,0.8)";
        ctx.fillRect(bx - 4, by - 4, bw + 8, bh + 8);
        ctx.fillStyle = "#3d4651";
        ctx.fillRect(bx, by, bw, bh);
        const good = BAR_HALF * (1 - s.rules.bar.good), perfect = BAR_HALF * (1 - s.rules.bar.perfect);
        ctx.fillStyle = "#5cc56a";
        ctx.fillRect(bx + (c - good) * bw, by, good * 2 * bw, bh);
        ctx.fillStyle = "#ffd84a";
        ctx.fillRect(bx + (c - perfect) * bw, by, Math.max(4, perfect * 2 * bw), bh);
        if (hit) { // a flash over the bar and a thick marker where it landed, then the word
          ctx.globalAlpha = 0.45 * kick;
          ctx.fillStyle = hitColor;
          ctx.fillRect(bx - 4, by - 4, bw + 8, bh + 8);
          ctx.globalAlpha = 1;
          ctx.fillStyle = hitColor;
          ctx.fillRect(bx + hit.at * bw - 5, by - 10, 10, bh + 20);
          const word = grade;
          ctx.font = `bold ${16 + Math.round(6 * kick)}px sans-serif`;
          ctx.textAlign = "center";
          ctx.fillStyle = "rgba(0,0,0,0.8)";
          ctx.fillText(word, bx + hit.at * bw + 1, by - 15);
          ctx.fillStyle = hitColor;
          ctx.fillText(word, bx + hit.at * bw, by - 16);
        } else {
          ctx.fillStyle = "#ffffff";
          ctx.fillRect(bx + barPos(now) * bw - 3, by - 7, 6, bh + 14);
        }
      }
    }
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
    ctx.restore();
  };

  // ---- the mouse: click to walk, click a thing to walk up and act ----
  const tileAt = (e: MouseEvent): [number, number] | null => {
    const s = g.current, cv = canvas.current;
    if (!s.visit || !cv || !s.cam) return null;
    const r = cv.getBoundingClientRect();
    const x = Math.floor((e.clientX - r.left + s.cam[0]) / TILE), y = Math.floor((e.clientY - r.top + s.cam[1]) / TILE);
    return inside(x, y) ? [x, y] : null;
  };
  const click = (e: MouseEvent) => {
    const t = tileAt(e);
    const s = g.current;
    if (!t || modal.current) return;
    if (s.work && t[0] === s.work.at[0] && t[1] === s.work.at[1] && !s.path.length) return primary(); // (clicking what you work: a hit / the hook)
    stop();
    const doing = actionable(...t);
    s.mark = { x: t[0], y: t[1], at: performance.now(), act: doing };
    if (doing) {
      // walk to a tile beside it (the server wants you right next to it, not on a diagonal), then start
      const path = route(SIDES.map(([dx, dy]) => [t[0] + dx, t[1] + dy] as [number, number]));
      if (!path) return setNote({ text: "You can't get there from here.", bad: true });
      s.path = path;
      s.then = t;
    } else {
      const path = route([t]);
      if (!path) return setNote({ text: "You can't get there from here.", bad: true });
      s.path = path;
    }
  };

  if (!legend) return <div class="page-pad"><div class="card muted">{note?.text ?? "Walking ashore…"}</div></div>;

  return (
    <SceneFrame id="world" title={title} howTo={HOW_TO} keys={fishing ? FISH_KEYS : KEYS} guideKeys={KEYS} active={active} class="world">
      <div class="world-view" ref={host}>
        <canvas ref={canvas} onClick={click} onMouseMove={(e) => {
          const t = tileAt(e);
          g.current.hover = t;
          e.currentTarget.style.cursor = t && actionable(...t) ? "pointer" : "default";
        }} onMouseLeave={() => { g.current.hover = null; }} />
      </div>
      <div class="world-corner">
        {cave && (
          <div class="world-cave" title={`${cave.label}: ${cave.warning}. Pressure ${Math.round(cave.pressure)}, the roof may fall ${cave.risk}% per tile broken. ${g.current.visit?.wild === "cave" ? "Take the ladder up to climb out and keep the pack." : "Bank the pack at the minecart."}`}>
            <span class={cave.risk >= 5 ? "error-text" : ""}>Roof {cave.risk}%</span>
            <div class="world-pressure"><div style={{ width: `${cave.pressure}%` }} /></div>
            <span class="muted">Pack {cave.pack.reduce((n, i) => n + i.quantity, 0)}</span>
          </div>
        )}
        <Toasts toasts={toast.toasts} />
      </div>
      <button class={`world-run ${running ? "on" : ""}`} onClick={toggleRun} title="Run on / off (R)">
        🏃 {running ? "Running" : "Walking"} <Key k="r" />
      </button>
      {biteShown && (
        <div class={`world-banner ${biteLeaving ? "fade-out" : "fade-in"}`} aria-live="assertive">
          <div class="world-banner-title display">It's biting!</div>
          <div class="world-banner-sub"><KeyButton k="space" class="primary" onClick={hookLine}>Hook it</KeyButton></div>
        </div>
      )}
      {combo && (
        <div class="world-combo fade-in" aria-live="assertive">
          <div class="world-combo-steps">
            {combo.steps.map((st, i) => (
              <span class={`world-combo-step ${i < combo.i ? "done" : i === combo.i ? "now" : ""}`}>
                {st === "left" ? "←" : st === "right" ? "→" : st === "reel" ? "Space" : "?"}
              </span>
            ))}
          </div>
          <div class="world-combo-time"><div style={{ animationDuration: `${combo.seconds}s` }} /></div>
          <div class="small muted">Slack: {"♥".repeat(Math.max(0, combo.slack)) || "none left"}</div>
        </div>
      )}
      {talkShown && (
        <Dialogue key={talkShown.name} leaving={talkLeaving} name={talkShown.name} portrait={talkShown.portrait}
          line={talkShown.lines[talkShown.i]} last={talkShown.i + 1 >= talkShown.lines.length} typing={!lowEffects}
          onNext={() => {
            if (talk && talk.i + 1 < talk.lines.length) return setTalk({ ...talk, i: talk.i + 1 });
            setTalk(null);
            if (talk?.coco) setToolFor({ focus: null }); // Coco's last line opens her tools, every time you talk to her
          }}
          onClose={() => setTalk(null)} />
      )}
      {toolFor && (
        <CocoTools focus={toolFor.focus} onLoggedOut={onLoggedOut} onClose={() => setToolFor(null)}
          onBought={(name) => { setNote({ text: `Coco gave you a ${name}.` }); get<{ tools: ToolSlot[] }>("/world/tools").then((r) => setTools(r.tools)).catch(() => {}); }} />
      )}
      {soonShown && (
        <StationPanel kind={soonShown} leaving={soonLeaving} onClose={() => setSoon(null)} onLoggedOut={onLoggedOut}
          onChanged={() => { onBanked(); get<{ tools: ToolSlot[] }>("/world/tools").then((r) => setTools(r.tools)).catch(() => {}); }} />
      )}
    </SceneFrame>
  );
}
