// The mine (the Discord rules, played with keys). Phase 1 replaces it with the Delve scene (scenes/mining/); until then it already
// sits in the shared scene frame with the lantern backdrop, and its strike bar freezes to show how each strike landed.
import { useCallback, useEffect, useRef, useState } from "preact/hooks";
import { get, LoggedOut, post } from "../api";
import { PhaserView } from "../scenes/PhaserView";
import { mineBackdrop } from "../scenes/mine/MineBackdrop";
import { type SceneKey, SceneFrame, useScene } from "../scenes/SceneFrame";
import { useSettings } from "../settings";
import type { AheadCell, DugCell, Item, MineEvent, MineState, Run, Site, Summary } from "../types";
import { ItemChip, ItemIcon } from "../ui/Icon";
import { KeyButton, useKeys } from "../ui/keys";
import { floatUp, shake } from "../ui/motion";
import { landing, StrikeBar, type StrikeControl } from "./StrikeBar";

const MAX_QUEUED = 8; // presses waiting for the server; a spammer's extra presses wait their turn instead of vanishing

const FEEL: Record<string, { label: string; glyph: string }> = {
  soft: { label: "Soft rock", glyph: "" },
  firm: { label: "Firm rock", glyph: "" },
  hard: { label: "Hard rock", glyph: "" },
  rich: { label: "Rich lode", glyph: "✨" },
  hole: { label: "Wyrmhole", glyph: "🌀" },
};

const OUTCOME: Record<string, string> = {
  left: "You climbed out safely",
  collapse: "The mine collapsed!",
  wyrmhole: "You broke into a wyrmhole!",
  floor: "You reached the vault!",
};

const plain = (s: string) => s.replace(/<a?:\w+:\d+>/g, "").trim();

function items(list?: Item[]) {
  return (list ?? []).map((i) => `${i.quantity ?? ""} ${i.name}`.trim()).join(", ");
}

/** One short line per thing a dig did, for the toast stack. */
function describe(e: MineEvent): string[] {
  const lines: string[] = [];
  if (e.collapsed) lines.push(`💥 Collapse! Lost ${items(e.lost) || "nothing"}`);
  if (e.wyrmhole) lines.push("🌀 You broke into a wyrmhole!");
  if (e.second_wind) lines.push("🫁 Second Wind! The rock holds: brace now (R)");
  if (e.lifeline) lines.push("🛟 Lifeline! The reactor held the tunnel");
  if (e.found?.length) lines.push(`⛏️ ${items(e.found)}`);
  if (e.vented) lines.push("💨 A vent: the pressure drops");
  if (e.caches) lines.push("📦 Supplies: +1 brace");
  if (e.milestone) lines.push(`🏁 Checkpoint at row ${e.milestone}: your pack is safe`);
  if (e.vault?.length) lines.push(`🏆 The vault: ${items(e.vault)}`);
  if (e.kind === "brace") lines.push("🪵 You brace the tunnel");
  if (e.kind === "bomb" && !e.collapsed) lines.push("💣 Boom!");
  return lines;
}

const HOW_TO = (
  <>
    <p>Dig down row by row and bring ore back up. Harder rock holds better ore but adds more <b>pressure</b>; pressure means a
      collapse, and a collapse loses what you carry. Leave before it caves in, or push on for the vault at the bottom.</p>
    <p>Every swing plays the <b>strike bar</b>: press <b>Space</b> while the marker is in the gold. A Perfect strike adds the least
      pressure. Good and Perfect strikes in a row build a <b>chain</b>: more ore and a chance to crit. A miss or a pause breaks it.</p>
  </>
);

const KEYS: SceneKey[] = [
  { k: "a", label: "Move left" },
  { k: "d", label: "Move right" },
  { k: "space", label: "Dig" },
  { k: "r", label: "Brace" },
  { k: "b", label: "Bomb" },
  { k: "p", label: "Ping" },
  { k: "l", label: "Leave" },
];

export function Mine({ onBanked, onLoggedOut }: { onBanked: () => void; onLoggedOut: () => void }) {
  const [state, setState] = useState<MineState | null>(null);
  const [sites, setSites] = useState<Site[]>([]);
  const [site, setSite] = useState<string>("");
  const [hint, setHint] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [toasts, setToasts] = useState<{ id: number; text: string }[]>([]);
  const busy = useRef(false);
  const strike = useRef<StrikeControl>({ press: () => 0 });
  const [chain, setChain] = useState(0);
  const chainTimer = useRef(0);
  const digs = useRef<number[]>([]); // the qualities of presses still waiting to go to the server
  const bridge = useRef<Record<string, number>>({ danger: 0, lanternX: 0.5, lanternY: 0.35 });
  const live = useRef<HTMLDivElement>(null);
  const { lowEffects } = useSettings();

  const fail = (e: unknown) => (e instanceof LoggedOut ? onLoggedOut() : setError((e as Error).message));

  useEffect(() => {
    get<{ sites: Site[]; hint: string | null }>("/mining/sites").then((r) => {
      setSites(r.sites);
      setHint(r.hint);
      setSite((s) => s || r.sites[r.sites.length - 1]?.id || "");
    }).catch(fail);
    get<MineState>("/mining/run").then(setState).catch(fail);
  }, []);

  const toast = (lines: string[]) => {
    const now = Date.now();
    const fresh = lines.map((text, i) => ({ id: now + i, text }));
    setToasts((t) => [...fresh, ...t].slice(0, 4));
    setTimeout(() => setToasts((t) => t.filter((x) => !fresh.some((f) => f.id === x.id))), 3500);
  };

  /** Applies a server reply: the new state, the toast, the finds rising from the tile dug, and banking. */
  const settle = (next: MineState, picked: Element | null | undefined) => {
    setState(next);
    const event = next.event;
    if (event?.kind === "dig") {
      // the chain is the server's; the page just shows it, and lets it lapse on screen when the window runs out
      setChain(event.chain ?? 0);
      clearTimeout(chainTimer.current);
      chainTimer.current = window.setTimeout(() => setChain(0), (next.run?.strike.chain_window ?? 2.5) * 1000);
      if (picked && !lowEffects) hitEffects(picked, event);
    }
    if (event) {
      toast(describe(event));
      // "+2 Iron Ore" rises from the tile you dug
      event.found?.forEach((item, i) => setTimeout(() => picked && floatUp(`+${item.quantity ?? 1} ${item.name}`, picked,
        { color: item.rarity >= 5 ? `var(--r${item.rarity})` : undefined, big: item.rarity >= 5 }), i * 160));
      if (event.collapsed) shake(live.current, 10);
    }
    if (next.run?.finished) onBanked();
  };

  const act = useCallback(async (path: string, body: unknown = {}) => {
    if (busy.current) return; // one action at a time
    busy.current = true;
    setError(null);
    const picked = live.current?.querySelector(".shaft-row.current .tile.picked") ?? live.current;
    try {
      settle(await post<MineState>(path, body), picked);
    } catch (e) {
      fail(e);
    } finally {
      busy.current = false;
      if (digs.current.length) void drain(); // presses that came in while this was on its way
    }
  }, [onBanked]);

  // Every press digs, one request at a time, in order. A press that lands while a request is on its way waits in the queue
  // rather than being dropped, so a spammer's presses all count.
  const drain = async () => {
    if (busy.current) return; // act() drains the queue when it finishes
    busy.current = true;
    setError(null);
    try {
      while (digs.current.length) {
        const quality = digs.current.shift() ?? 0;
        const picked = live.current?.querySelector(".shaft-row.current .tile.picked") ?? live.current;
        const next = await post<MineState>("/mining/dig", { strike: Math.round(quality * 1000) / 1000 });
        settle(next, picked);
        if (next.run?.finished) { digs.current = []; break; } // the run is over: the rest of the presses have nothing to dig
      }
    } catch (e) {
      digs.current = [];
      fail(e);
    } finally {
      busy.current = false;
    }
  };

  const start = () => act("/mining/start", { location: site || null });
  const dig = () => {
    // The press is judged now, against the marker as it is, so a quick strike counts from the moment of the press.
    const quality = strike.current.press();
    const tile = live.current?.querySelector(".shaft-row.current .tile.picked");
    if (tile) {
      const { word, kind } = landing(quality);
      floatUp(word, tile, { color: kind === "perfect" ? "#f2b705" : kind === "good" ? "#5cc56a" : "#e2574c", big: kind === "perfect" });
      if (!lowEffects) shake(tile, kind === "miss" ? 2 : 5);
    }
    digs.current.push(quality);
    if (digs.current.length > MAX_QUEUED) digs.current.shift();
    void drain();
  };

  const run = state?.run;
  const running = !!run && !run.finished;

  // The backdrop's lantern follows the pick; its light reddens with the pressure.
  useEffect(() => {
    bridge.current.danger = running ? Math.min(1, (run?.pressure ?? 0) / 100) : 0;
    const frame = live.current?.closest(".scene-frame")?.getBoundingClientRect();
    const tile = live.current?.querySelector(".shaft-row.current .tile.picked")?.getBoundingClientRect();
    if (frame && tile) {
      bridge.current.lanternX = (tile.left + tile.width / 2 - frame.left) / frame.width;
      bridge.current.lanternY = (tile.top + tile.height / 2 - frame.top) / frame.height;
    }
  }, [state]);

  const move = (step: number) => act("/mining/move", { step });
  useKeys("Mine", running ? [
    { keys: ["a", "arrowleft"], label: "Move left", run: () => move(-1) },
    { keys: ["d", "arrowright"], label: "Move right", run: () => move(1) },
    { keys: ["space", "s", "arrowdown"], label: "Dig (strike)", run: dig },
    { keys: ["r"], label: "Brace", run: () => act("/mining/brace") },
    { keys: ["b"], label: "Bomb", run: () => act("/mining/bomb") },
    { keys: ["p"], label: "Ping", run: () => act("/mining/ping") },
    { keys: ["l"], label: "Leave the mine", run: () => act("/mining/leave") },
  ] : [
    { keys: ["enter", "space"], label: "Start mining", run: () => sites.length && start() },
  ]);

  return (
    <SceneFrame id="mine" title="The mine" howTo={HOW_TO} keys={running ? KEYS : [{ k: "enter", label: "Start mining" }]} guideKeys={KEYS} pausable={running}
      backdrop={<MineBackground bridge={bridge.current} lowEffects={lowEffects} />}>
      <div class="mine page-pad">
        {error && <div class="banner error" onClick={() => setError(null)}>{error}</div>}
        <div class="toasts">{toasts.map((t) => <div class="toast" key={t.id}>{t.text}</div>)}</div>
        {running ? (
          <div class="mine-live" ref={live}>
            <Shaft run={run} />
            <aside class="mine-side">
              <MineHeader run={run} />
              <Gauge run={run} />
              <ChainBadge chain={chain} cap={run.strike.chain_cap} />
              <Strike run={run} control={strike.current} />
              <div class="controls">
                <KeyButton k="a" onClick={() => move(-1)}>◀</KeyButton>
                <KeyButton k="space" class="primary big" onClick={dig}>⛏️ Dig</KeyButton>
                <KeyButton k="d" onClick={() => move(1)}>▶</KeyButton>
              </div>
              <div class="controls">
                <KeyButton k="r" onClick={() => act("/mining/brace")} disabled={run.braces <= 0 && !run.second_wind}>🪵 Brace ({run.braces})</KeyButton>
                <KeyButton k="b" onClick={() => act("/mining/bomb")} disabled={run.bombs <= 0}>💣 Bomb ({run.bombs})</KeyButton>
                {run.ping && <KeyButton k="p" onClick={() => act("/mining/ping")}>📡 Ping</KeyButton>}
                <KeyButton k="l" class="ghost" onClick={() => act("/mining/leave")}>🪜 Leave</KeyButton>
              </div>
              <Haul items={run.haul} />
            </aside>
          </div>
        ) : (
          <div class="mine-idle">
            {state?.summary && run && <Result summary={state.summary} run={run} />}
            <div class="card start">
              <h2 class="display">Head down a mine</h2>
              <p class="muted">Dig row by row. Harder rock holds better ore but adds more pressure, and pressure means collapse.
                Strike in the gold to dig clean. Leave before it caves in, or push for the vault.</p>
              {sites.length > 0 && (
                <div class="row">
                  <select value={site} onChange={(e) => setSite(e.currentTarget.value)}>
                    {sites.map((s) => <option value={s.id}>{s.icon.text ?? ""} {s.name}</option>)}
                  </select>
                  <KeyButton k="enter" class="primary" onClick={start}>{state?.summary ? "Mine again" : "Start mining"}</KeyButton>
                </div>
              )}
              {hint && <p class={sites.length ? "muted small" : "banner info"}>🧭 {hint}</p>}
            </div>
          </div>
        )}
      </div>
    </SceneFrame>
  );
}

/** The big chain counter: it grows with the chain, and sits quiet at zero so the layout does not jump. */
function ChainBadge({ chain, cap }: { chain: number; cap: number }) {
  return (
    <div class="chain" style={{ textAlign: "center", minHeight: 44, opacity: chain > 1 ? 1 : 0.25, fontSize: 20 + Math.min(chain, cap) * 2 }}>
      <b>{chain > 1 ? `x${chain}` : "x1"}</b> <span class="muted small">{chain >= cap ? "chain (max)" : "chain"}</span>
    </div>
  );
}

/** A burst of sparks off the tile that was struck, plus a bigger pop for a crit. Skipped on Low effects by the caller. */
function hitEffects(tile: Element, event: MineEvent) {
  const box = tile.getBoundingClientRect();
  const n = event.crit ? 14 : (event.chain ?? 0) > 1 ? 8 : 4;
  for (let i = 0; i < n; i++) {
    const spark = document.createElement("div");
    spark.style.cssText = `position:fixed;z-index:60;pointer-events:none;width:5px;height:5px;background:${event.crit ? "#f2b705" : "#ffe278"};` +
      `left:${box.left + box.width / 2}px;top:${box.top + box.height / 2}px`;
    document.body.appendChild(spark);
    const a = Math.random() * Math.PI * 2, r = 24 + Math.random() * 36;
    spark.animate([{ transform: "translate(0,0)", opacity: 1 }, { transform: `translate(${Math.cos(a) * r}px,${Math.sin(a) * r}px)`, opacity: 0 }],
      { duration: 450, easing: "ease-out" }).onfinish = () => spark.remove();
  }
  if (event.crit) floatUp("CRIT!", tile, { color: "#f2b705", big: true });
}

/** The strike bar, paused with the scene. */
function Strike({ run, control }: { run: Run; control: StrikeControl }) {
  const { paused } = useScene();
  return <StrikeBar spot={run.strike.window} seconds={run.strike.seconds} control={control} paused={paused} />;
}

function MineBackground({ bridge, lowEffects }: { bridge: Record<string, number>; lowEffects: boolean }) {
  const { paused } = useScene();
  return <PhaserView scene={mineBackdrop} bridge={bridge} paused={paused} off={lowEffects} fallbackClass="mine-fallback" />;
}

function MineHeader({ run }: { run: Run }) {
  return (
    <div class="mine-head">
      <div>
        <h2>{run.site.name}</h2>
        <div class="muted">{run.mine_type.name} · {plain(run.mine_type.description)}</div>
      </div>
      <div class="depth">Row <b>{run.depth}</b>/{run.floor}</div>
    </div>
  );
}

function Gauge({ run }: { run: Run }) {
  const hot = run.risk >= 0.15 ? "hot" : run.risk >= 0.05 ? "warm" : "";
  return (
    <div class={`gauge ${hot}`}>
      <div class="gauge-top">
        <span>Pressure</span>
        <span>{plain(run.warning.emoji)} {run.warning.name} · {(run.risk * 100).toFixed(1)}% collapse</span>
      </div>
      <div class="gauge-track"><div class="gauge-fill" style={{ width: `${Math.min(100, run.pressure)}%` }} /></div>
      {run.second_wind && <div class="error-text">The rock is holding… brace now!</div>}
    </div>
  );
}

function Shaft({ run }: { run: Run }) {
  const cursors = new Set(run.cursors);
  return (
    <div class="shaft" style={{ "--cols": run.columns }}>
      <div class="shaft-label muted">Dug</div>
      {run.dug.map((row) => (
        <div class="shaft-row past">
          <span class="row-no">{row.depth + 1}</span>
          {row.cells.map((cell) => <PastCell cell={cell} />)}
        </div>
      ))}
      <div class="shaft-label you">▼ You are here</div>
      {run.ahead.map((row, i) => (
        <div class={`shaft-row ${i === 0 ? "current" : "later"}`}>
          <span class={`row-no ${run.milestones.includes(row.depth + 1) ? "milestone" : ""}`}>{row.depth + 1}</span>
          {row.cells.map((cell, col) => <AheadTile cell={cell} picked={i === 0 && cursors.has(col)} />)}
        </div>
      ))}
      {run.depth + run.ahead.length >= run.floor && <div class="vault">🏆 The vault</div>}
    </div>
  );
}

function AheadTile({ cell, picked }: { cell: AheadCell; picked: boolean }) {
  const feel = FEEL[cell.feel];
  return (
    <div class={`tile feel-${cell.feel} ${picked ? "picked" : ""}`} title={feel.label}>
      {cell.item ? <ItemIcon item={cell.item} size={44} /> : <span class="tile-glyph">{feel.glyph}</span>}
      {(cell.feel === "soft" || cell.feel === "firm" || cell.feel === "hard") && <span class="tile-feel">{cell.feel}</span>}
      {cell.best && <span class="mark">🧲</span>}
      {cell.vent && <span class="mark">💨</span>}
      {picked && <span class="pick">⛏️</span>}
    </div>
  );
}

function PastCell({ cell }: { cell: DugCell }) {
  return (
    <div class={`tile past ${cell.dug ? "dug" : ""}`}>
      {cell.dug && (cell.item ? <ItemIcon item={cell.item} size={34} /> :
        <span class="tile-glyph">{cell.sign === "vent" ? "💨" : cell.sign === "cache" ? "📦" : "·"}</span>)}
    </div>
  );
}

function Haul({ items: list }: { items: Item[] }) {
  return (
    <div class="haul">
      <div class="muted">Your pack</div>
      {list.length === 0 ? <div class="muted small">Nothing yet</div> : <div class="chips">{list.map((i) => <ItemChip item={i} />)}</div>}
    </div>
  );
}

function Result({ summary, run }: { summary: Summary; run: Run }) {
  const bad = summary.outcome === "collapse";
  return (
    <div class={`card result ${bad ? "bad" : "good"}`}>
      <h2 class="display">{OUTCOME[summary.outcome] ?? "The mine is over"}</h2>
      <p class="muted">{run.site.name} · row {summary.depth} of {run.floor} · {summary.lodes} lodes dug · +{summary.xp.toLocaleString()} mining xp</p>
      {summary.haul.length ? <div class="chips">{summary.haul.map((i) => <ItemChip item={i} size={40} />)}</div> : <p class="muted">You came back empty-handed.</p>}
      {summary.notes.map((n) => <p class="note">{n}</p>)}
      {summary.outcome === "wyrmhole" && <p class="muted small">Wyrmholes aren't in the app yet; your haul is banked.</p>}
    </div>
  );
}
