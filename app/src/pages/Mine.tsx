// The mine (the Discord rules, played with keys). Phase 1 replaces it with the Delve scene (scenes/mining/); until then it already
// sits in the shared scene frame with the lantern backdrop, and its strike bar freezes to show how each strike landed.
import { useEffect, useRef } from "preact/hooks";
import { PhaserView } from "../scenes/PhaserView";
import { mineBackdrop } from "../scenes/mine/MineBackdrop";
import { type SceneKey, SceneFrame, useScene } from "../scenes/SceneFrame";
import { useSettings } from "../settings";
import type { AheadCell, DugCell, Item, MineEvent, Run, Summary } from "../types";
import { Icon, ItemChip, ItemIcon } from "../ui/Icon";
import { sparks } from "../ui/hitfx";
import { KeyButton, useKeys } from "../ui/keys";
import { floatUp, shake } from "../ui/motion";
import { StrikeBar, type StrikeControl } from "./StrikeBar";
import { plain, type MineLook, useMining } from "./useMining";

const FEEL: Record<string, { label: string; art?: string }> = {
  soft: { label: "Soft rock" },
  firm: { label: "Firm rock" },
  hard: { label: "Hard rock" },
  rich: { label: "Rich lode", art: "ui_sparkle" },
  hole: { label: "Wyrmhole", art: "ui_small_wyrmhole" },
};
const I = ({ n, size = 20 }: { n: string; size?: number }) => <Icon art={[n]} size={size} />;

const OUTCOME: Record<string, string> = {
  left: "You climbed out safely",
  collapse: "The mine collapsed!",
  wyrmhole: "You broke into a wyrmhole!",
  floor: "You reached the vault!",
};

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
  const live = useRef<HTMLDivElement>(null);
  const bridge = useRef<Record<string, number>>({ danger: 0, lanternX: 0.5, lanternY: 0.35 });
  const { lowEffects } = useSettings();
  const pickedTile = () => live.current?.querySelector(".shaft-row.current .tile.picked") ?? live.current ?? null;
  const look = useRef<MineLook>({});
  look.current = {
    target: pickedTile,
    onPress: (_q, kind, word) => {
      const tile = live.current?.querySelector(".shaft-row.current .tile.picked");
      if (!tile) return;
      floatUp(word, tile, { color: kind === "perfect" ? "#f2b705" : kind === "good" ? "#5cc56a" : "#e2574c", big: kind === "perfect" });
      if (!lowEffects) shake(tile, kind === "miss" ? 2 : 5);
    },
    onResult: (_next, event, picked) => {
      if (!event) return;
      if (event.kind === "dig" && picked && !lowEffects) hitEffects(picked, event);
      // "+2 Iron Ore" rises from the tile you dug
      event.found?.forEach((item, i) => setTimeout(() => picked && floatUp(`+${item.quantity ?? 1} ${item.name}`, picked,
        { color: item.rarity >= 5 ? `var(--r${item.rarity})` : undefined, big: item.rarity >= 5 }), i * 160));
      if (event.collapsed) shake(live.current, 10);
    },
  };
  const { state, run, running, sites, site, setSite, hint, error, setError, toasts, chain, strike, act, start, dig, move } =
    useMining(onBanked, onLoggedOut, look);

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
        {running && run ? (
          <div class="mine-live" ref={live}>
            <Shaft run={run} />
            <aside class="mine-side">
              <MineHeader run={run} />
              <Gauge run={run} />
              <ChainBadge chain={chain} cap={run.strike.chain_cap} />
              <Strike run={run} control={strike} />
              <div class="controls">
                <KeyButton k="a" onClick={() => move(-1)}><I n="ui_prev" /></KeyButton>
                <KeyButton k="space" class="primary big" onClick={dig}><I n="ui_dig" /> Dig</KeyButton>
                <KeyButton k="d" onClick={() => move(1)}><I n="ui_next" /></KeyButton>
              </div>
              <div class="controls">
                <KeyButton k="r" onClick={() => act("/mining/brace")} disabled={run.braces <= 0 && !run.second_wind}><I n="ui_brace" /> Brace ({run.braces})</KeyButton>
                <KeyButton k="b" onClick={() => act("/mining/bomb")} disabled={run.bombs <= 0}><I n="ui_bomb" /> Bomb ({run.bombs})</KeyButton>
                {run.ping && <KeyButton k="p" onClick={() => act("/mining/ping")}><I n="ui_radar" /> Ping</KeyButton>}
                <KeyButton k="l" class="ghost" onClick={() => act("/mining/leave")}><I n="ui_door" /> Leave</KeyButton>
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
                    {sites.map((s) => <option value={s.id}>{s.name}</option>)}
                  </select>
                  <KeyButton k="enter" class="primary" onClick={start}>{state?.summary ? "Mine again" : "Start mining"}</KeyButton>
                </div>
              )}
              {hint && <p class={sites.length ? "muted small" : "banner info"}><I n="ui_tips" /> {hint}</p>}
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

/** A burst of pixel sparks off the tile that was struck, plus a bigger pop for a crit. Skipped on Low effects by the caller. */
function hitEffects(tile: Element, event: MineEvent) {
  sparks(tile, event.crit ? 14 : (event.chain ?? 0) > 1 ? 8 : 4, !!event.crit);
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
      <div class="shaft-label you"><I n="ui_down" size={16} /> You are here</div>
      {run.ahead.map((row, i) => (
        <div class={`shaft-row ${i === 0 ? "current" : "later"}`}>
          <span class={`row-no ${run.milestones.includes(row.depth + 1) ? "milestone" : ""}`}>{row.depth + 1}</span>
          {row.cells.map((cell, col) => <AheadTile cell={cell} picked={i === 0 && cursors.has(col)} />)}
        </div>
      ))}
      {run.depth + run.ahead.length >= run.floor && <div class="vault"><I n="ui_vault" /> The vault</div>}
    </div>
  );
}

function AheadTile({ cell, picked }: { cell: AheadCell; picked: boolean }) {
  const feel = FEEL[cell.feel];
  return (
    <div class={`tile feel-${cell.feel} ${picked ? "picked" : ""}`} title={feel.label}>
      {cell.item ? <ItemIcon item={cell.item} size={44} /> : <span class="tile-glyph">{feel.art && <I n={feel.art} size={32} />}</span>}
      {(cell.feel === "soft" || cell.feel === "firm" || cell.feel === "hard") && <span class="tile-feel">{cell.feel}</span>}
      {cell.best && <span class="mark"><I n="ui_magnet" /></span>}
      {cell.vent && <span class="mark"><I n="ui_vent" /></span>}
      {picked && <span class="pick"><I n="ui_dig" size={28} /></span>}
    </div>
  );
}

function PastCell({ cell }: { cell: DugCell }) {
  return (
    <div class={`tile past ${cell.dug ? "dug" : ""}`}>
      {cell.dug && (cell.item ? <ItemIcon item={cell.item} size={34} /> :
        <span class="tile-glyph">{cell.sign === "vent" ? <I n="ui_vent" /> : cell.sign === "cache" ? <I n="ui_cache" /> : "·"}</span>)}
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
