// The fight, as the app plays it: a tension bar and the fish's runs. Plain logic, no drawing. The server sent the fish's numbers
// (`Fight`); this turns key presses into the report the server judges (reeled, strain peaks, seconds, one steer per run). The server
// replays the steers against the truth, so a hidden run's real direction is only known after the fight.
import type { Fight, FishRun } from "../../types";

export const RED = 0.85; // the red zone of the tension bar...
export const RED_HOLD = 0.6; // ...seconds in it before the line strains (one strain peak spends one slack)
const RELIEF = 0.6; // where the tension drops to after a strain (the line gives a little)
const LEAD = 0.8; // seconds before the first run
const TIRED_RISE = 0.35; // a tired fish barely pulls back...
const TIRED_REEL = 1.6; // ...so reeling is quicker
const SWEEP = 1.1; // seconds for the cast meter to fill (then it falls back)

export interface Window {
  start: number;
  end: number;
}

export interface FightState {
  t: number; // seconds of fight
  tension: number; // 0..1
  reeled: number; // 0..1
  red: number; // seconds in the red so far
  peaks: number; // strain peaks
  wrong: number; // runs known to be steered wrong (or not at all)
  steer: string[]; // per run: "left" | "right" | ""
  closed: boolean[]; // per run: its window is over
  over: "" | "landed" | "snapped";
}

export function start(f: Fight): FightState {
  return { t: 0, tension: 0.25, reeled: 0, red: 0, peaks: 0, wrong: 0, steer: f.runs.map(() => ""), closed: f.runs.map(() => false), over: "" };
}

/** When each run comes: spread over about the time a steady reel takes, never closer than a run plus a breath. */
export function schedule(f: Fight): Window[] {
  const n = f.runs.length;
  if (!n) return [];
  const gap = Math.max(f.run_seconds + 0.35, (f.reel_seconds * 1.3 - LEAD) / n);
  return f.runs.map((_, i) => ({ start: LEAD + i * gap, end: LEAD + i * gap + f.run_seconds }));
}

/** The run happening now, if any. */
export function activeRun(s: FightState, sched: Window[]): number {
  return sched.findIndex((w, i) => !s.closed[i] && s.t >= w.start && s.t < w.end);
}

/** Slack still left as far as the app can tell (hidden runs are judged by the server, after the fight). */
export const slackLeft = (s: FightState, f: Fight) => f.slack - s.peaks - s.wrong;

const needsSteer = (run: FishRun) => run !== "tired";

/** A or D pressed: the first press in a run counts. Returns how it went, for the on-screen feedback. */
export function steer(s: FightState, f: Fight, sched: Window[], dir: "left" | "right"): "good" | "wrong" | "guess" | null {
  const i = activeRun(s, sched);
  if (s.over || i < 0 || !needsSteer(f.runs[i]) || s.steer[i]) return null;
  s.steer[i] = dir;
  if (f.runs[i] === "hidden") return "guess";
  if (f.runs[i] !== dir) {
    s.wrong += 1;
    if (slackLeft(s, f) < 0) s.over = "snapped";
    return "wrong";
  }
  return "good";
}

/** One frame. Returns "strain" when the line strains this frame, "missed" when a run ended unsteered. */
export function step(s: FightState, f: Fight, sched: Window[], dt: number, holding: boolean): "strain" | "missed" | null {
  if (s.over) return null;
  let event: "strain" | "missed" | null = null;
  s.t += dt;
  sched.forEach((w, i) => {
    if (!s.closed[i] && s.t >= w.end) {
      s.closed[i] = true;
      if (needsSteer(f.runs[i]) && !s.steer[i]) { // a run nobody steered counts as a wrong one (as the server judges it)
        s.wrong += 1;
        event = "missed";
      }
    }
  });
  const i = activeRun(s, sched);
  const run = i >= 0 ? f.runs[i] : null;
  const tired = run === "tired";
  const fighting = run !== null && !tired && (s.steer[i] === "" || (run !== "hidden" && s.steer[i] !== run));
  if (holding) {
    s.tension += f.rise * dt * (tired ? TIRED_RISE : 1);
    if (s.tension < RED) s.reeled += (dt / f.reel_seconds) * (tired ? TIRED_REEL : 1);
  } else {
    s.tension -= f.fall * dt;
  }
  if (fighting) {
    s.tension += f.run_pull * dt;
    s.reeled -= f.run_back * dt; // a runner takes line back out
  }
  s.tension = Math.min(1, Math.max(0, s.tension));
  const lastEnd = sched.length ? sched[sched.length - 1].end : 0;
  s.reeled = Math.min(s.t < lastEnd ? 0.96 : 1, Math.max(0, s.reeled)); // (it comes in only once every run is over)
  if (s.tension >= RED) {
    s.red += dt;
    if (s.red >= RED_HOLD) {
      s.peaks += 1;
      s.red = 0;
      s.tension = RELIEF;
      event = "strain";
    }
  } else {
    s.red = Math.max(0, s.red - dt * 2);
  }
  if (slackLeft(s, f) < 0) s.over = "snapped";
  else if (s.reeled >= 1) s.over = "landed";
  return event;
}

/** The cast meter at `seconds` of holding: fills, then falls back (so a full throw is timing, not just holding). */
export function meter(seconds: number): number {
  const x = (seconds / SWEEP) % 2;
  return x <= 1 ? x : 2 - x;
}
