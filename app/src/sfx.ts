// Sound effects (Minifantasy Dungeon SFX, converted to small .m4a in public/sfx). One call: `sfx("hit")`. Silent when the Sound
// setting is off. A browser or the Mac app may refuse sound before the first click; that is swallowed, the next one plays.
import { settings } from "./settings";

const FILES = {
  hit: ["hit_1", "hit_2", "hit_3"], // a strike landing on a tree or rock (one picked at random)
  miss: ["miss"], // a whiff
  loot: ["loot"], // items land in the pack
  rare: ["rare"], // a rare find (the chest)
  open: ["open"], // a menu opens
  close: ["close"], // back to the island
  crash: ["crash"], // the roof came down
} as const;
export type Sfx = keyof typeof FILES;

const VOLUME = 0.5;
const cache = new Map<string, HTMLAudioElement>();

export function sfx(name: Sfx): void {
  if (!settings().sound || typeof Audio === "undefined") return;
  const options = FILES[name];
  const file = options[Math.floor(Math.random() * options.length)];
  try {
    let base = cache.get(file);
    if (!base) {
      base = new Audio(`${import.meta.env.BASE_URL}sfx/${file}.m4a`);
      base.preload = "auto";
      cache.set(file, base);
    }
    const a = base.cloneNode() as HTMLAudioElement; // a copy, so quick repeats overlap instead of cutting each other off
    a.volume = VOLUME;
    void a.play().catch(() => {});
  } catch {
    /* no audio device: the game goes on silently */
  }
}
