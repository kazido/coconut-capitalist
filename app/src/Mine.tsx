import { useCallback, useEffect, useRef, useState } from "preact/hooks";
import { get, LoggedOut, post } from "./api";
import { Icon, ItemChip } from "./Icon";
import { StrikeBar } from "./StrikeBar";
import type { AheadCell, DugCell, Item, MineEvent, MineState, Run, Site, Summary } from "./types";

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

export function Mine({ onBanked, onLoggedOut }: { onBanked: () => void; onLoggedOut: () => void }) {
  const [state, setState] = useState<MineState | null>(null);
  const [sites, setSites] = useState<Site[]>([]);
  const [site, setSite] = useState<string>("");
  const [hint, setHint] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [toasts, setToasts] = useState<{ id: number; text: string }[]>([]);
  const [round, setRound] = useState(0);
  const [flash, setFlash] = useState<number | null>(null);
  const [shake, setShake] = useState(false);
  const busy = useRef(false);
  const strike = useRef<() => number>(() => 0);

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

  const act = useCallback(async (path: string, body: unknown = {}) => {
    if (busy.current) return; // one action at a time: a held key must not dig twice
    busy.current = true;
    setError(null);
    try {
      const next = await post<MineState>(path, body);
      setState(next);
      if (next.event) {
        toast(describe(next.event));
        if (next.event.collapsed) { setShake(true); setTimeout(() => setShake(false), 500); }
      }
      if (next.run?.finished) onBanked();
    } catch (e) {
      fail(e);
    } finally {
      busy.current = false;
    }
  }, [onBanked]);

  const start = () => { setFlash(null); act("/mining/start", { location: site || null }); };
  const dig = () => {
    const quality = strike.current();
    setFlash(quality);
    setRound((r) => r + 1);
    act("/mining/dig", { strike: Math.round(quality * 1000) / 1000 });
  };

  const run = state?.run;
  const live = run && !run.finished;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement || e.repeat) return;
      const key = e.key.toLowerCase();
      if (!live) {
        if ((key === "enter" || key === " ") && sites.length) { e.preventDefault(); start(); }
        return;
      }
      const actions: Record<string, () => void> = {
        arrowleft: () => act("/mining/move", { step: -1 }), a: () => act("/mining/move", { step: -1 }),
        arrowright: () => act("/mining/move", { step: 1 }), d: () => act("/mining/move", { step: 1 }),
        " ": dig, arrowdown: dig, s: dig,
        b: () => act("/mining/bomb"), r: () => act("/mining/brace"), p: () => act("/mining/ping"), l: () => act("/mining/leave"),
      };
      if (actions[key]) { e.preventDefault(); actions[key](); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [live, act, site, sites]);

  return (
    <div class="mine">
      {error && <div class="banner error" onClick={() => setError(null)}>{error}</div>}
      <div class="toasts">{toasts.map((t) => <div class="toast" key={t.id}>{t.text}</div>)}</div>
      {live ? (
        <div class={`mine-live ${shake ? "shake" : ""}`}>
          <Shaft run={run} />
          <aside class="mine-side">
            <MineHeader run={run} />
            <Gauge run={run} />
            <StrikeBar spot={run.strike.window} seconds={run.strike.seconds} round={round} reading={strike} flash={flash} />
            <div class="controls">
              <button onClick={() => act("/mining/move", { step: -1 })} title="A or ←">◀</button>
              <button class="primary big" onClick={dig} title="Space">⛏️ Dig</button>
              <button onClick={() => act("/mining/move", { step: 1 })} title="D or →">▶</button>
            </div>
            <div class="controls">
              <button onClick={() => act("/mining/brace")} disabled={run.braces <= 0 && !run.second_wind} title="R">🪵 Brace ({run.braces})</button>
              <button onClick={() => act("/mining/bomb")} disabled={run.bombs <= 0} title="B">💣 Bomb ({run.bombs})</button>
              {run.ping && <button onClick={() => act("/mining/ping")} title="P">📡 Ping</button>}
              <button class="ghost" onClick={() => act("/mining/leave")} title="L">🪜 Leave</button>
            </div>
            <p class="keys">Keys: <kbd>A</kbd>/<kbd>D</kbd> move · <kbd>Space</kbd> dig · <kbd>R</kbd> brace · <kbd>B</kbd> bomb · <kbd>L</kbd> leave</p>
            <Haul items={run.haul} />
          </aside>
        </div>
      ) : (
        <div class="mine-idle">
          {state?.summary && run && <Result summary={state.summary} run={run} />}
          <div class="card start">
            <h2>⛏️ Head down a mine</h2>
            <p class="muted">Dig row by row. Harder rock holds better ore but adds more pressure, and pressure means collapse.
              Strike in the gold to dig clean. Leave before it caves in, or push for the vault.</p>
            {sites.length > 0 && (
              <div class="row">
                <select value={site} onChange={(e) => setSite(e.currentTarget.value)}>
                  {sites.map((s) => <option value={s.id}>{s.icon.text ?? ""} {s.name}</option>)}
                </select>
                <button class="primary" onClick={start}>{state?.summary ? "Mine again" : "Start mining"}</button>
                <span class="keys">or press <kbd>Enter</kbd></span>
              </div>
            )}
            {hint && <p class={sites.length ? "muted small" : "banner info"}>🧭 {hint}</p>}
          </div>
        </div>
      )}
    </div>
  );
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
      {cell.item ? <Icon icon={cell.item.icon} size={26} /> : <span class="tile-glyph">{feel.glyph}</span>}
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
      {cell.dug && (cell.item ? <Icon icon={cell.item.icon} size={22} /> :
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
      <h2>{OUTCOME[summary.outcome] ?? "The mine is over"}</h2>
      <p class="muted">{run.site.name} · row {summary.depth} of {run.floor} · {summary.lodes} lodes dug · +{summary.xp.toLocaleString()} mining xp</p>
      {summary.haul.length ? <div class="chips">{summary.haul.map((i) => <ItemChip item={i} size={26} />)}</div> : <p class="muted">You came back empty-handed.</p>}
      {summary.notes.map((n) => <p class="note">{n}</p>)}
      {summary.outcome === "wyrmhole" && <p class="muted small">Wyrmholes aren't in the app yet; your haul is banked.</p>}
    </div>
  );
}
