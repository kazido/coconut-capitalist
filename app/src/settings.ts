// Player settings, saved in this browser/app (localStorage). One small store every page reads; `useSettings()` re-renders on change.
import { useEffect, useState } from "preact/hooks";
import { DEFAULT_PAIRING } from "./theme/fonts";

export interface Settings {
  apiUrl: string; // the game server; the Mac app and the browser build both default to this machine's dev server
  keyHints: boolean; // show the little key badges on buttons
  lowEffects: boolean; // no shaders, particles or big animations (also follows the OS "reduce motion" setting)
  fonts: string; // a font pairing id (theme/fonts.ts)
  sound: boolean; // sound effects (sfx.ts)
  devWorld: boolean; // show the old top-down World (the island you walk around). Off: the app opens on the Map page (router.ts)
}

const KEY = "cococap.settings";
const DEFAULTS: Settings = {
  apiUrl: import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8765",
  keyHints: true,
  lowEffects: typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches,
  fonts: DEFAULT_PAIRING,
  sound: true,
  devWorld: false,
};

function load(): Settings {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") };
  } catch {
    return { ...DEFAULTS };
  }
}

let current = load();
const listeners = new Set<(s: Settings) => void>();

export const settings = (): Settings => current;
export const defaultSettings = (): Settings => ({ ...DEFAULTS });

export function updateSettings(patch: Partial<Settings>): void {
  current = { ...current, ...patch };
  try {
    localStorage.setItem(KEY, JSON.stringify(current));
  } catch {
    /* private window: settings last for this visit only */
  }
  listeners.forEach((fn) => fn(current));
}

export function onSettings(fn: (s: Settings) => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function useSettings(): Settings {
  const [s, set] = useState(current);
  useEffect(() => onSettings(set), []);
  return s;
}
