// Mining IN a location scene: no page swap. It draws over the rock spot's rectangle: the strike bar and chain counter on the rock, a
// small pressure/row readout, ore as a toast. Space swings, A/D pick the column, R brace, B bomb, Esc climbs out (banks the pack).
// All the rules live in useMining; this is only the look.
import { useEffect, useRef } from "preact/hooks";
import { post } from "../api";
import { useSettings } from "../settings";
import { sfx } from "../sfx";
import type { MineState } from "../types";
import { Icon } from "../ui/Icon";
import { sparks } from "../ui/hitfx";
import { KeyButton, useKeys } from "../ui/keys";
import { floatUp, shake } from "../ui/motion";
import { StrikeBar } from "./StrikeBar";
import { type MineLook, useMining } from "./useMining";

export interface Rect { x: number; y: number; w: number; h: number } // percent of the scene

export function SceneMining({ rect, rockEl, onExit, onBanked, onLoggedOut }: {
  rect: Rect; rockEl: () => Element | null; onExit: () => void; onBanked: () => void; onLoggedOut: () => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const { lowEffects } = useSettings();
  const look = useRef<MineLook>({});
  look.current = {
    target: () => box.current,
    onPress: (_q, kind, word) => {
      const at = box.current;
      if (!at) return;
      floatUp(word, { x: at.getBoundingClientRect().left + at.clientWidth / 2, y: at.getBoundingClientRect().top + at.clientHeight * 0.45 },
        { color: kind === "perfect" ? "#f2b705" : kind === "good" ? "#5cc56a" : "#e2574c", big: kind === "perfect" });
      if (!lowEffects) shake(rockEl(), kind === "miss" ? 2 : 6);
    },
    onResult: (_n, event, picked) => {
      if (!event || !picked) return;
      const r = picked.getBoundingClientRect();
      const at = { x: r.left + r.width / 2, y: r.top + r.height * 0.6 };
      if (event.kind === "dig") sparks(at, event.crit ? 14 : (event.chain ?? 0) > 1 ? 8 : 4, !!event.crit);
      if (event.crit) floatUp("CRIT!", at, { color: "#f2b705", big: true });
      event.found?.forEach((item, i) => setTimeout(() => floatUp(`+${item.quantity ?? 1} ${item.name}`, { x: at.x, y: at.y - 30 },
        { color: item.rarity >= 5 ? `var(--r${item.rarity})` : undefined, big: item.rarity >= 5 }), i * 160));
      if (event.collapsed && !lowEffects) shake(rockEl(), 12);
    },
  };
  const m = useMining(onBanked, onLoggedOut, look);
  const { run, running, state } = m;

  // Step into the rock: resume the run in progress, or start a fresh one the first time the state is known.
  const started = useRef(false);
  useEffect(() => {
    if (!m.ready || started.current || running || !m.sites.length) return;
    started.current = true;
    void m.start();
  }, [m.ready, m.sites.length, running]);

  /** Climb out: bank the pack (the server's Leave), then back to the scene. */
  const climb = async () => {
    onExit();
    if (running) {
      try { await post<MineState>("/mining/leave"); } catch { /* the run stays; the Mine page can pick it up */ }
      sfx("loot");
      onBanked();
    }
  };

  useKeys("Mining", running ? [
    { keys: ["space", "s", "arrowdown"], label: "Swing", run: m.dig },
    { keys: ["a", "arrowleft"], label: "Move left", run: () => m.move(-1) },
    { keys: ["d", "arrowright"], label: "Move right", run: () => m.move(1) },
    { keys: ["r"], label: "Brace", run: () => m.act("/mining/brace") },
    { keys: ["b"], label: "Bomb", run: () => m.act("/mining/bomb") },
    { keys: ["escape"], label: "Climb out (bank the pack)", run: climb },
  ] : [
    { keys: ["enter", "space"], label: "Mine again", run: () => m.sites.length && m.start() },
    { keys: ["escape"], label: "Back to the scene", run: onExit },
  ], { modal: true });

  const style = { left: `${rect.x}%`, top: `${rect.y}%`, width: `${rect.w}%`, height: `${rect.h}%` };
  return (
    <div class="loc-mine" style={style} ref={box}>
      {m.error && <div class="loc-mine-note error" onClick={() => m.setError(null)}>{m.error}</div>}
      {running && run ? (
        <>
          <div class="loc-mine-top">
            <div class="loc-mine-chain" style={{ opacity: m.chain > 1 ? 1 : 0.4 }}>
              <b>x{Math.max(1, m.chain)}</b> <span>{m.chain >= run.strike.chain_cap ? "chain (max)" : "chain"}</span>
            </div>
            <StrikeBar spot={run.strike.window} seconds={run.strike.seconds} control={m.strike} />
          </div>
          <div class="loc-mine-foot">
            <span>Row <b>{run.depth}</b></span>
            <span class={run.risk >= 0.15 ? "hot" : ""}>{(run.risk * 100).toFixed(0)}% risk</span>
            <KeyButton k="space" class="primary" onClick={m.dig}><Icon art={["ui_dig"]} size={20} /> Swing</KeyButton>
            <KeyButton k="escape" class="ghost" onClick={climb}>Out</KeyButton>
          </div>
        </>
      ) : (
        <div class="loc-mine-idle">
          {state?.summary && run ? (
            <p><b>{state.summary.outcome === "collapse" ? "The rock caved in!" : "Out safe."}</b> {state.summary.haul.length
              ? state.summary.haul.map((i) => `${i.quantity ?? 1} ${i.name}`).join(", ") : "Nothing in the pack."} +{state.summary.xp} xp</p>
          ) : <p class="muted">{m.hint ?? "Stepping up to the rock…"}</p>}
          <div class="row">
            {m.sites.length > 0 && <KeyButton k="enter" class="primary" onClick={() => m.start()}>Mine again</KeyButton>}
            <KeyButton k="escape" onClick={onExit}>Back</KeyButton>
          </div>
        </div>
      )}
      <div class="loc-mine-toasts">{m.toasts.map((t) => <div class="loc-mine-toast" key={t.id}>{t.text}</div>)}</div>
    </div>
  );
}
