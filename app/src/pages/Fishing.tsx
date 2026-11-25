// Fishing: charge a cast, hook the bite, fight the fish (docs/plans/app-fishing.md). The server rolls what bites when the line goes in
// (POST /fishing/cast), judges the bite by its own clock (/hook), and decides the fight from the plain numbers we report (/land).
// The picture is a Phaser scene (scenes/fishing/FishingScene.ts) fed through `bridge`; everything the player must read is in the DOM.
import { useEffect, useRef, useState } from "preact/hooks";
import { get, LoggedOut, post } from "../api";
import { PhaserView } from "../scenes/PhaserView";
import { type SceneKey, SceneFrame, useScene } from "../scenes/SceneFrame";
import * as fight from "../scenes/fishing/fight";
import { fishingScene, PHASE } from "../scenes/fishing/FishingScene";
import { useSettings } from "../settings";
import type { Fight, FishingWaters, FishLine, Landed, Water } from "../types";
import { Icon, ItemChip, ItemIcon } from "../ui/Icon";
import { KeyButton, useKeys } from "../ui/keys";
import { floatUp, popIn, shake } from "../ui/motion";

type Phase = keyof typeof PHASE;

const HOW_TO = (
  <>
    <p><b>Cast:</b> hold <b>Space</b>. The meter fills and falls back: let go at the top for a long throw. Farther out lives everything
      nearer plus the rarer fish.</p>
    <p><b>Bite:</b> when the bobber splashes, press <b>Space</b> fast.</p>
    <p><b>Fight:</b> hold <b>Space</b> to reel, let go when the tension bar is in the red, or the line strains. When the fish runs,
      press <b>A</b> or <b>D</b> the way it goes. A <b>?</b> run hides in the spray: its direction follows the fish's habit (learn it
      from catching that fish). A tired fish barely pulls: reel hard. Each strain or wrong run spends one slack; run out and the line snaps.</p>
  </>
);

const KEYS: SceneKey[] = [
  { k: "space", label: "Cast (hold) · hook · reel (hold)" },
  { k: "a", label: "Steer left" },
  { k: "d", label: "Steer right" },
  { k: "w", label: "Next water" },
  { k: "q", label: "Quick cast (Double Hook)" },
];

const LOST: Record<string, string> = {
  snapped: "The line snapped!",
  too_fast: "The line snapped: it came in too fast.",
  not_reeled: "It slipped off the hook.",
  late: "Too slow: it got away.",
};

export function Fishing({ want, onBanked, onLoggedOut }: { want?: string | null; onBanked: () => void; onLoggedOut: () => void }) {
  const [info, setInfo] = useState<FishingWaters | null>(null);
  const [waterId, setWaterId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [phase, setPhaseState] = useState<Phase>("idle");
  const [result, setResult] = useState<Landed | null>(null);
  const [lostWhy, setLostWhy] = useState<string | null>(null);
  const [, setFrame] = useState(0);
  const [toast, setToast] = useState<{ text: string; kind: string } | null>(null);
  const bridge = useRef<Record<string, number>>({ phase: 0, power: 0, reeled: 0, tension: 0, run: 0, splash: 0, snap: 0, caught: 0 });
  const g = useRef({
    phase: "idle" as Phase, line: null as FishLine | null, chargeAt: 0, biteAt: 0, biteEnd: 0, holding: false, busy: false,
    fight: null as Fight | null, state: null as fight.FightState | null, sched: [] as fight.Window[], offerUntil: 0, flashUntil: 0,
  });
  const hud = useRef<HTMLDivElement>(null);
  const { lowEffects } = useSettings();

  const fail = (e: unknown) => (e instanceof LoggedOut ? onLoggedOut() : setError((e as Error).message));
  const setPhase = (p: Phase) => { g.current.phase = p; bridge.current.phase = PHASE[p]; setPhaseState(p); };
  const flash = (text: string, kind = "") => { setToast({ text, kind }); setTimeout(() => setToast((t) => (t?.text === text ? null : t)), 1400); };

  const loadWaters = () => get<FishingWaters>("/fishing/waters").then((r) => {
    setInfo(r);
    setWaterId((w) => (r.waters.some((x) => x.id === w) ? w : (want && r.waters.some((x) => x.id === want) ? want : r.waters[r.waters.length - 1]?.id) ?? ""));
  }).catch(fail);
  useEffect(() => { loadWaters(); }, []);

  const water: Water | undefined = info?.waters.find((w) => w.id === waterId);

  // ---- the actions --------------------------------------------------------------------------------------------
  const charge = () => {
    if (!water || g.current.busy) return;
    setResult(null);
    setLostWhy(null);
    g.current.chargeAt = performance.now();
    setPhase("charging");
  };

  const throwLine = async (quick = false) => {
    const power = quick ? 1 : fight.meter((performance.now() - g.current.chargeAt) / 1000);
    bridge.current.power = power;
    g.current.busy = true;
    try {
      const r = await post<{ line: FishLine }>("/fishing/cast", quick ? { quick: true } : { water: waterId, power: Math.round(power * 1000) / 1000 });
      g.current.line = r.line;
      bridge.current.power = r.line.power;
      g.current.biteAt = performance.now() + r.line.bite_in * 1000;
      g.current.biteEnd = g.current.biteAt + r.line.window * 1000;
      g.current.offerUntil = 0;
      setPhase("waiting");
      if (!quick) loadWaters(); // (a radar battery may have been used)
    } catch (e) {
      setPhase("idle");
      fail(e);
    } finally {
      g.current.busy = false;
    }
  };

  const hook = async () => {
    if (g.current.busy) return;
    g.current.busy = true;
    try {
      const r = await post<{ line: FishLine }>("/fishing/hook");
      const f = r.line.fight!;
      g.current.line = r.line;
      g.current.fight = f;
      g.current.state = fight.start(f);
      g.current.sched = fight.schedule(f);
      setPhase("fight");
    } catch (e) {
      lose("late");
      if (!(e instanceof Error) || !/got away|slow/i.test(e.message)) fail(e);
    } finally {
      g.current.busy = false;
    }
  };

  const lose = (why: string) => {
    setLostWhy(why);
    bridge.current.snap += 1;
    shake(hud.current, 8);
    setPhase("over");
  };

  const finish = async () => {
    const s = g.current.state!;
    g.current.busy = true;
    try {
      const out = await post<Landed>("/fishing/land", { reeled: s.reeled, strain_peaks: s.peaks, seconds: s.t, steer: s.steer });
      setResult(out);
      if (out.caught && out.catch) {
        bridge.current.caught += 1;
        setLostWhy(null);
        setPhase("over");
        const at = hud.current;
        if (at) setTimeout(() => floatUp(`+${out.catch!.xp} xp`, at, { color: "var(--good)" }), 200);
        g.current.offerUntil = out.quick_seconds ? performance.now() + out.quick_seconds * 1000 : 0;
        g.current.flashUntil = out.catch.hallucination ? performance.now() + 8000 : 0;
        onBanked();
        loadWaters();
      } else {
        lose(out.reason || "snapped");
      }
    } catch (e) {
      fail(e);
      setPhase("over");
    } finally {
      g.current.busy = false;
    }
  };

  const nextWater = () => {
    if (!info?.waters.length) return;
    const i = info.waters.findIndex((w) => w.id === waterId);
    setWaterId(info.waters[(i + 1) % info.waters.length].id);
  };

  // ---- every frame ----------------------------------------------------------------------------------------------
  const onFrame = useRef((_dt: number) => {});
  onFrame.current = (dt: number) => {
    const s = g.current;
    const now = performance.now();
    if (s.phase === "charging") bridge.current.power = fight.meter((now - s.chargeAt) / 1000);
    if (s.phase === "waiting" && now >= s.biteAt) {
      bridge.current.splash += 1;
      setPhase("bite");
    }
    if (s.phase === "bite" && now > s.biteEnd && !s.busy) lose("late");
    if (s.phase === "fight" && s.state && s.fight && !s.busy) {
      const ev = fight.step(s.state, s.fight, s.sched, dt, s.holding);
      if (ev === "strain") { flash("The line strains!", "bad"); shake(hud.current, 4); }
      if (ev === "missed") flash("It ran and you didn't follow!", "bad");
      const i = fight.activeRun(s.state, s.sched);
      const run = i >= 0 ? s.fight.runs[i] : null;
      bridge.current.run = run === "left" ? -1 : run === "right" ? 1 : run === "hidden" ? 2 : run === "tired" ? 3 : 0;
      bridge.current.tension = s.state.tension;
      bridge.current.reeled = s.state.reeled;
      if (s.state.over) finish();
    }
    setFrame((n) => n + 1);
  };

  const steerTo = (dir: "left" | "right") => {
    const s = g.current;
    if (s.phase !== "fight" || !s.state || !s.fight) return;
    const how = fight.steer(s.state, s.fight, s.sched, dir);
    if (how === "good") flash("Good!", "good");
    if (how === "wrong") { flash("Wrong way!", "bad"); shake(hud.current, 4); }
    if (how === "guess") flash("A guess… we'll see", "");
  };

  // ---- keys -----------------------------------------------------------------------------------------------------
  const space = {
    keys: ["space"], label: "Cast (hold) · hook · reel (hold)", repeat: true,
    run: (e: KeyboardEvent) => {
      if (e.repeat) return;
      const p = g.current.phase;
      g.current.holding = true;
      if (p === "idle" || p === "over") charge();
      else if (p === "waiting") flash("Too early: wait for the splash", "");
      else if (p === "bite") hook();
    },
    up: () => {
      g.current.holding = false;
      if (g.current.phase === "charging") throwLine();
    },
  };
  useKeys("Fishing", [
    space,
    { keys: ["a", "arrowleft"], label: "Steer left", run: () => steerTo("left") },
    { keys: ["d", "arrowright"], label: "Steer right", run: () => steerTo("right") },
    { keys: ["w"], label: "Next water", run: () => (g.current.phase === "idle" || g.current.phase === "over") && nextWater() },
    { keys: ["q"], label: "Quick cast (Double Hook)", run: () => g.current.offerUntil > performance.now() && !g.current.busy && throwLine(true) },
  ]);

  // ---- drawing --------------------------------------------------------------------------------------------------
  const s = g.current;
  const now = performance.now();
  const power = bridge.current.power;
  const reach = (p: number) => (water?.fish ?? []).filter((f) => f.distance <= p + (info?.reach ?? 0) + 1e-9).map((f) => f.id);
  const inReach = new Set(phase === "charging" || phase === "waiting" || phase === "bite" ? reach(power) : []);
  const keys = phase === "fight" ? KEYS.slice(0, 3) : phase === "idle" || phase === "over" ? [KEYS[0], KEYS[3], ...(s.offerUntil > now ? [KEYS[4]] : [])] : [KEYS[0]];

  return (
    <SceneFrame id="fishing" title="Fishing" howTo={HOW_TO} keys={keys} guideKeys={KEYS} pausable={phase !== "idle" && phase !== "over"}
      backdrop={<Backdrop bridge={bridge.current} lowEffects={lowEffects} />}>
      <Ticker onFrame={onFrame} />
      <div class="fishing page-pad">
        {error && <div class="banner error" onClick={() => setError(null)}>{error}</div>}
        <div class="fishing-hud" ref={hud}>
          {toast && <div class={`fishing-toast ${toast.kind}`}>{toast.text}</div>}
          {phase === "idle" && !result && <div class="fishing-prompt card">Hold <b>Space</b> to cast {water ? `into ${water.name}` : ""}</div>}
          {phase === "charging" && <PowerMeter power={power} water={water} />}
          {phase === "waiting" && <div class="fishing-prompt card">Waiting for a bite… <span class="muted">(about {Math.max(0, Math.ceil((s.biteAt - now) / 1000))} s)</span></div>}
          {phase === "bite" && <div class="fishing-bite display">! <span>Space!</span></div>}
          {phase === "fight" && s.state && s.fight && s.line?.fish && <FightHud line={s.line} f={s.fight} st={s.state} sched={s.sched} />}
          {phase === "over" && (result?.caught && result.catch ? <CatchCard out={result} flashing={s.flashUntil > now} offer={s.offerUntil > now ? (s.offerUntil - now) / 1000 : 0} />
            : <LostCard why={lostWhy} out={result} />)}
        </div>
        <aside class="fishing-side">
          {info && info.waters.length === 0 && <p class="banner info">{info.hint ?? "No water is open to you yet."}</p>}
          {water && (
            <div class="card">
              <div class="fishing-water-head">
                <h2>{water.icon.text ?? ""} {water.name}</h2>
                {info && info.waters.length > 1 && <KeyButton k="w" class="ghost small" onClick={nextWater} disabled={phase !== "idle" && phase !== "over"}>Next water</KeyButton>}
              </div>
              <p class="muted small">{water.description}</p>
              <div class="fishing-fish">
                {water.fish.map((f) => (
                  <div class={`fishing-fish-row ${inReach.size && !inReach.has(f.id) ? "out" : ""}`} title={`${Math.round(f.distance * 100)}% out`}>
                    <ItemChip item={f} /> <span>{f.name}</span> <span class="muted small">{f.distance === 0 ? "near" : f.distance >= 0.99 ? "far" : ""}</span>
                  </div>
                ))}
              </div>
              {info?.radar && <p class="muted small"><Icon art={["ui_radar"]} size={20} /> Radar {info.radar.on ? `on (${info.radar.batteries} batteries)` : "off"}: not set up in the app yet</p>}
            </div>
          )}
          {info && info.quests.length > 0 && (
            <div class="card">
              <h3>Quests</h3>
              {info.quests.map((q) => (
                <div class={`fishing-quest ${q.done ? "done" : ""}`}>
                  <ItemChip item={q.fish} /> <span>{q.text}</span> <span class="muted small">{q.done ? <Icon art={["ui_check"]} size={16} /> : `${q.progress}/${q.count}`}</span>
                </div>
              ))}
            </div>
          )}
        </aside>
      </div>
    </SceneFrame>
  );
}

/** Calls `onFrame` every animation frame, except while the scene is paused. */
function Ticker({ onFrame }: { onFrame: { current: (dt: number) => void } }) {
  const { paused } = useScene();
  useEffect(() => {
    if (paused) return;
    let raf = 0;
    let last = performance.now();
    const loop = (t: number) => {
      onFrame.current(Math.min(0.05, (t - last) / 1000));
      last = t;
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [paused]);
  return null;
}

function Backdrop({ bridge, lowEffects }: { bridge: Record<string, number>; lowEffects: boolean }) {
  const { paused } = useScene();
  return <PhaserView scene={fishingScene} bridge={bridge} paused={paused} off={lowEffects} fallbackClass="fishing-fallback" />;
}

function PowerMeter({ power, water }: { power: number; water?: Water }) {
  return (
    <div class="card fishing-meter">
      <div class="muted small">Let go of <b>Space</b> to throw</div>
      <div class="fishing-meter-track">
        <div class="fishing-meter-fill" style={{ width: `${power * 100}%` }} />
        {water?.fish.map((f) => <span class="fishing-meter-mark" style={{ left: `${f.distance * 100}%` }} title={f.name} />)}
      </div>
      <div class="fishing-meter-ends muted small"><span>near</span><span>far</span></div>
    </div>
  );
}

const RUN_TEXT: Record<string, string> = { left: "◄ It runs left!", right: "It runs right! ►", hidden: "? Spray: which way?", tired: "It's tired: reel!" };

function FightHud({ line, f, st, sched }: { line: FishLine; f: Fight; st: fight.FightState; sched: fight.Window[] }) {
  const i = fight.activeRun(st, sched);
  const run = i >= 0 ? f.runs[i] : null;
  const left = i >= 0 ? Math.max(0, (sched[i].end - st.t) / (sched[i].end - sched[i].start)) : 0;
  const slack = Math.max(0, fight.slackLeft(st, f));
  return (
    <div class="card fishing-fight">
      <div class="fishing-fight-head">
        <ItemIcon item={line.fish!} size={48} />
        <div>
          <h2>{line.fish!.name}</h2>
          <div class="muted small">T{line.fish!.rarity} · a {f.kind}</div>
        </div>
        <div class="fishing-slack" title="Slack: strains or wrong runs your rod forgives">
          {Array.from({ length: f.slack }, (_, n) => <span class={n < slack ? "on" : ""} />)}
          {f.slack === 0 && <span class="muted small">no slack</span>}
        </div>
      </div>
      <div class="fishing-bar-label small"><span>Tension</span>{st.red > 0 && <span class="bad">Ease off!</span>}</div>
      <div class={`fishing-tension ${st.tension >= fight.RED ? "hot" : ""}`}>
        <div class="fishing-tension-fill" style={{ width: `${st.tension * 100}%` }} />
        <div class="fishing-tension-red" style={{ left: `${fight.RED * 100}%` }} />
      </div>
      <div class="fishing-bar-label small"><span>Reeled in</span><span>{Math.round(st.reeled * 100)}%</span></div>
      <div class="fishing-reel"><div class="fishing-reel-fill" style={{ width: `${st.reeled * 100}%` }} /></div>
      <div class={`fishing-run ${run ?? "none"}`}>
        {run ? <>{RUN_TEXT[run]}{run !== "tired" && st.steer[i] && <span class="muted"> · you went {st.steer[i]}</span>}</> : <span class="muted">Hold Space to reel</span>}
        {run && <div class="fishing-run-time" style={{ width: `${left * 100}%` }} />}
      </div>
    </div>
  );
}

function CatchCard({ out, flashing, offer }: { out: Landed; flashing: boolean; offer: number }) {
  const c = out.catch!;
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => popIn(ref.current), []);
  return (
    <div class="card fishing-result good" ref={ref} style={{ "--tier": `var(--r${c.fish.rarity})` }}>
      <div class="fishing-result-head">
        <ItemIcon item={c.fish} size={96} />
        <div>
          <div class="eyebrow">You caught</div>
          <h2 class="display">{c.fish.quantity && c.fish.quantity > 1 ? `${c.fish.quantity}× ` : ""}{c.fish.name}</h2>
          <div class="muted">{c.size} cm · T{c.fish.rarity} · +{c.xp} xp{c.bits ? ` · +${c.bits.toLocaleString()} bits` : ""}</div>
        </div>
      </div>
      {c.haul.length > 1 && <div class="fishing-haul">{c.haul.map((i) => <span class="fishing-haul-item"><ItemChip item={i} /> {i.quantity}× {i.name}</span>)}</div>}
      {c.notes.map((n) => <p class="note">{n}</p>)}
      {out.reveals.map((r) => <p class="note muted">The hidden run went {r.was} (after {r.before}).</p>)}
      {c.hallucination && <p class="note"><Icon art={["ui_swirl"]} size={20} /> {flashing ? <>You see numbers: <b class="display">{c.hallucination}</b> (remember them)</> : "The numbers fade… something shiny may be down there."}</p>}
      {offer > 0 && <p class="note good"><Icon art={["ui_hook"]} size={20} /> Double Hook! Press <b>Q</b> for a quick cast ({Math.ceil(offer)} s)</p>}
      <p class="muted small">Hold <b>Space</b> to cast again</p>
    </div>
  );
}

function LostCard({ why, out }: { why: string | null; out: Landed | null }) {
  return (
    <div class="card fishing-result bad">
      <h2 class="display">{LOST[why ?? ""] ?? "It got away."}</h2>
      {out?.reveals.map((r) => <p class="note muted">The hidden run went {r.was} (after {r.before}).</p>)}
      <p class="muted small">Hold <b>Space</b> to cast again</p>
    </div>
  );
}
