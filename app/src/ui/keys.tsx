// The keymap: ONE keyboard listener for the whole app. Pages and scenes register "layers" of key bindings with `useKeys`; the newest
// layer gets a key first, so a scene's Space never fights the shell's keys. A `modal` layer (a dialog, the key sheet) swallows every key
// it does not use. Every binding has a label, so the `?` key sheet and the on-screen hints are always right.
import type { ComponentChildren } from "preact";
import { createContext } from "preact";
import { useContext, useEffect, useRef, useState } from "preact/hooks";
import { useSettings } from "../settings";

export interface Binding {
  keys: string[]; // normalised names: "a", "space", "escape", "arrowleft", "tab", "?", "/", "1"
  label: string; // what it does, for the key sheet ("Open the map")
  run: (e: KeyboardEvent) => void;
  hidden?: boolean; // works, but not listed on the key sheet (e.g. arrow-key aliases)
  inInputs?: boolean; // also fires while typing in a text box (Escape, Tab)
  repeat?: boolean; // fire on key auto-repeat too (moving a selection)
  up?: (e: KeyboardEvent | null) => void; // the key was let go (holding Space to reel); also called (with null) if the window loses focus
}

interface Layer {
  id: number;
  group: string; // heading on the key sheet ("Everywhere", "Inventory", "Mine")
  modal: boolean;
  global: boolean;
  over: boolean; // above the pages and scenes (the sidebar's Esc), but below dialogs
  bindings: () => Binding[];
}

let layers: Layer[] = [];
let nextId = 1;
const changed = new Set<() => void>();
const notify = () => changed.forEach((fn) => fn());

export function normalise(e: KeyboardEvent): string {
  if (e.key === " ") return "space";
  return e.key.length === 1 ? e.key.toLowerCase() : e.key.toLowerCase();
}

/** Pretty name for a key, as printed on a key cap. */
export function keyName(key: string): string {
  const names: Record<string, string> = {
    space: "Space", escape: "Esc", enter: "Enter", tab: "Tab", arrowleft: "←", arrowright: "→", arrowup: "↑", arrowdown: "↓",
    backspace: "⌫", shift: "Shift",
  };
  return names[key] ?? key.toUpperCase();
}

function typing(target: EventTarget | null): boolean {
  return target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement || target instanceof HTMLSelectElement ||
    (target instanceof HTMLElement && target.isContentEditable);
}

function onKeyDown(e: KeyboardEvent): void {
  if (e.metaKey || e.ctrlKey || e.altKey) return; // leave the OS / browser shortcuts alone (Cmd+Q, Ctrl+R...)
  const key = normalise(e);
  const inInput = typing(e.target);
  // The game owns the keyboard: no browser focus-cycling on Tab, and Space/Enter never "click" whatever button was last clicked.
  // Bindings still run below; only the browser's default action is cancelled.
  if (!inInput && (key === "tab" || key === "space" || key === "enter")) e.preventDefault();
  // Who gets a key first: dialogs (modal), then pages and scenes, then the global keys; newest first within each. (Registration order
  // alone is not enough: Preact runs a child's effects before its parent's, so the shell registers AFTER the page it shows.)
  const rank = (l: Layer) => (l.modal ? 3 : l.over ? 2 : l.global ? 0 : 1);
  const ordered = [...layers].sort((a, b) => rank(a) - rank(b) || a.id - b.id);
  for (let i = ordered.length - 1; i >= 0; i--) {
    const layer = ordered[i];
    const hit = layer.bindings().find((b) => b.keys.includes(key) && (!inInput || b.inInputs) && (!e.repeat || b.repeat));
    if (hit) {
      e.preventDefault();
      if (hit.up) held.set(key, hit);
      hit.run(e);
      return;
    }
    if (layer.modal) return;
  }
}

// A key held down whose binding wants to know when it is let go: the binding that got the press gets the release, even if the layers
// changed in between (so a scene never misses the end of a hold).
const held = new Map<string, Binding>();
function onKeyUp(e: KeyboardEvent): void {
  const key = normalise(e);
  const hit = held.get(key);
  if (!hit) return;
  held.delete(key);
  hit.up?.(e);
}
function releaseAll(): void {
  const all = [...held.values()];
  held.clear();
  all.forEach((b) => b.up?.(null));
}

if (typeof window !== "undefined") {
  window.addEventListener("keydown", onKeyDown);
  window.addEventListener("keyup", onKeyUp);
  window.addEventListener("blur", releaseAll);
}

/**
 * Register key bindings while this component is on screen. The bindings are read fresh on every key press, so they can close over
 * the latest state without re-registering.
 */
/** True inside the sidebar: its pages answer only to the mouse (their own keys are off, so the game's keys keep working), and no key caps show. */
export const KeysOff = createContext(false);

export function useKeys(group: string, bindings: Binding[], opts: { modal?: boolean; global?: boolean; over?: boolean; active?: boolean } = {}): void {
  const latest = useRef(bindings);
  latest.current = bindings;
  const off = useContext(KeysOff) && !opts.modal; // (a dialog inside the sidebar still takes its keys)
  const active = (opts.active ?? true) && !off;
  useEffect(() => {
    if (!active) return;
    const layer: Layer = { id: nextId++, group, modal: !!opts.modal, global: !!opts.global, over: !!opts.over, bindings: () => latest.current };
    layers = [...layers, layer];
    notify();
    return () => {
      layers = layers.filter((l) => l.id !== layer.id);
      notify();
    };
  }, [group, active, opts.modal, opts.global, opts.over]);
}

/** Every key that works right now, by group, for the key sheet. */
export function useActiveKeys(): { group: string; bindings: Binding[] }[] {
  const [, tick] = useState(0);
  useEffect(() => {
    const fn = () => tick((n) => n + 1);
    changed.add(fn);
    return () => changed.delete(fn);
  }, []);
  const groups = new Map<string, Binding[]>();
  for (const layer of [...layers].sort((a, b) => Number(a.global) - Number(b.global) || b.id - a.id)) {
    if (layer.modal) continue;
    const list = groups.get(layer.group) ?? [];
    list.push(...layer.bindings().filter((b) => !b.hidden));
    groups.set(layer.group, list);
  }
  return [...groups].map(([group, bindings]) => ({ group, bindings }));
}

/** A key cap. Hidden when the player turns key hints off (unless `always`, e.g. on the key sheet itself). */
export function Key({ k, always = false }: { k: string; always?: boolean }) {
  const { keyHints } = useSettings();
  const off = useContext(KeysOff);
  if ((!keyHints || off) && !always) return null;
  return <kbd class="key">{keyName(k)}</kbd>;
}

/** A button with its key cap in the corner: the one way buttons show their key. */
export function KeyButton({ k, class: cls = "", children, ...rest }: { k?: string; class?: string; children: ComponentChildren } &
  Omit<preact.JSX.ButtonHTMLAttributes<HTMLButtonElement>, "class">) {
  return (
    <button class={`keyed ${cls}`} {...rest}>
      {children}
      {k && <Key k={k} />}
    </button>
  );
}

/** Key caps for a binding: a long run ("1".."9") as "1–9", arrow aliases as the first arrow only. */
function capsFor(keys: string[]) {
  const shown = keys.filter((k, i) => i === 0 || !k.startsWith("arrow"));
  if (shown.length > 3) return <><Key k={shown[0]} always />–<Key k={shown[shown.length - 1]} always /></>;
  return shown.map((k) => <Key k={k} always />);
}

/** The `?` sheet: every key that works on this screen right now. */
export function KeySheet({ onClose }: { onClose: () => void }) {
  const groups = useActiveKeys();
  useKeys("Key sheet", [{ keys: ["escape", "?"], label: "Close", run: onClose }], { modal: true });
  return (
    <div class="overlay" onClick={onClose}>
      <div class="sheet card pop" onClick={(e) => e.stopPropagation()}>
        <div class="row spread">
          <h2 class="display">Keys</h2>
          <button class="ghost small" onClick={onClose}>Close <Key k="escape" always /></button>
        </div>
        <div class="sheet-groups">
          {groups.map((g) => (
            <section>
              <h3>{g.group}</h3>
              {g.bindings.map((b) => (
                <div class="sheet-row">
                  <span class="sheet-keys">{capsFor(b.keys)}</span>
                  <span>{b.label}</span>
                </div>
              ))}
            </section>
          ))}
        </div>
      </div>
    </div>
  );
}
