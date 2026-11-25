// Sound effects (Minifantasy Dungeon SFX and the pixel art pack chop, converted to small .m4a in public/sfx). One call: `sfx("hit")`. Silent when the Sound
// setting is off. The clips are decoded once into memory and played through Web Audio, so a sound starts the instant it is asked
// for, even ten times a second (an <audio> element copy re-opens the file every time and lags behind fast chopping).
import { settings } from "./settings";

const FILES = {
  hit: ["hit_1", "hit_2", "hit_3"], // a strike landing on a rock (one picked at random); the fallback when no bar grade is known
  chop: ["chop"], // an axe bite into a tree (pitch varies a little each time, so a run of chops doesn't sound identical)
  perfect: ["perfect"], // a rock strike that hits the bar's gold centre
  good: ["good"], // a rock strike inside the bar
  missed: ["missed"], // a rock strike that misses the bar
  miss: ["miss"], // a whiff
  loot: ["loot"], // items land in the pack
  rare: ["rare"], // a rare find (the chest)
  open: ["open"], // a menu opens
  close: ["close"], // back to the island
  crash: ["crash"], // the roof came down
} as const;
export type Sfx = keyof typeof FILES;

const VOLUME = 0.5;
let ctx: AudioContext | null = null;
let master: GainNode | null = null;
const buffers = new Map<string, AudioBuffer>();

/** Create the audio context and decode every clip. Needs a user gesture first (browsers refuse sound before one), so it runs on the first click or key. */
function start(): void {
  if (ctx || typeof AudioContext === "undefined") return;
  try {
    ctx = new AudioContext();
    master = ctx.createGain();
    master.gain.value = VOLUME;
    master.connect(ctx.destination);
    const files = new Set<string>(Object.values(FILES).flat());
    files.forEach((file) =>
      fetch(`${import.meta.env.BASE_URL}sfx/${file}.m4a`)
        .then((r) => r.arrayBuffer())
        .then((data) => ctx!.decodeAudioData(data))
        .then((buf) => buffers.set(file, buf))
        .catch(() => {}),
    );
  } catch {
    ctx = null; // no audio device: the game goes on silently
  }
}
if (typeof window !== "undefined") {
  for (const ev of ["pointerdown", "keydown"] as const) window.addEventListener(ev, () => { start(); void ctx?.resume(); }, { once: false, passive: true });
}

/** `varyPitch`: play a little higher or lower each time (about a semitone either way), so repeated sounds don't sound copied. */
export function sfx(name: Sfx, varyPitch = false): void {
  if (!settings().sound || !ctx || !master || ctx.state !== "running") return;
  const options = FILES[name];
  const buf = buffers.get(options[Math.floor(Math.random() * options.length)]);
  if (!buf) return;
  const src = ctx.createBufferSource();
  src.buffer = buf;
  if (varyPitch) src.playbackRate.value = 0.94 + Math.random() * 0.12;
  src.connect(master);
  src.start();
}
