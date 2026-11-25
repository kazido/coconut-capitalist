// The scene frame: what every real-time skill scene sits in, so they all behave the same way.
//  - a keys corner (this scene's keys, always on screen unless key hints are off),
//  - a "how to play" card the first time the scene opens (remembered per scene; `?` brings it back),
//  - pause on Esc (Resume / How to play / Leave), and `paused` for the scene to stop its clock,
//  - the low-effects switch, passed down so the scene can skip shaders and particles.
// Phase 1 skill scenes live in scenes/<skill>/ and render inside one of these (see scenes/README.md).
import type { ComponentChildren } from "preact";
import { createContext } from "preact";
import { useContext, useState } from "preact/hooks";
import { go } from "../router";
import { useSettings } from "../settings";
import { Key, KeyButton, useKeys } from "../ui/keys";

export interface SceneKey {
  k: string; // a key name as useKeys uses them ("space", "a", "arrowleft")
  label: string;
}

interface SceneState {
  paused: boolean;
  lowEffects: boolean;
}

const SceneContext = createContext<SceneState>({ paused: false, lowEffects: false });
/** Inside a scene: is it paused, and should it skip effects? */
export const useScene = () => useContext(SceneContext);

const seenKey = (id: string) => `cococap.howto.${id}`;
function seen(id: string): boolean {
  try {
    return localStorage.getItem(seenKey(id)) === "1";
  } catch {
    return false;
  }
}
function markSeen(id: string): void {
  try {
    localStorage.setItem(seenKey(id), "1");
  } catch {
    /* private window: the card shows again next time, which is fine */
  }
}

export function SceneFrame({ id, title, howTo, keys, guideKeys, pausable = true, active = true, backdrop, children, class: cls = "" }: {
  id: string; // remembers whether this scene's how-to card was seen
  title: string;
  howTo: ComponentChildren; // a few short lines: the goal, then what each key does
  keys: SceneKey[]; // the keys that work right now (the corner)
  guideKeys?: SceneKey[]; // every key of the scene, for the how-to card (defaults to `keys`)
  pausable?: boolean; // false while there is nothing running to pause (Esc then goes back as usual)
  active?: boolean; // false while a page is open over this scene (the island under a panel): its keys rest
  backdrop?: ComponentChildren; // the scene's background layer (a Phaser canvas), drawn behind the page
  children: ComponentChildren;
  class?: string;
}) {
  const { lowEffects, keyHints } = useSettings();
  const [showHowTo, setShowHowTo] = useState(() => !seen(id));
  const [paused, setPaused] = useState(false);
  const closeHowTo = () => { markSeen(id); setShowHowTo(false); };

  useKeys(title, [
    { keys: ["?"], label: "How to play", run: () => setShowHowTo(true) },
    ...(pausable ? [{ keys: ["escape"], label: "Pause", run: () => setPaused(true) }] : []),
  ], { active });

  return (
    <SceneContext.Provider value={{ paused: paused || showHowTo, lowEffects }}>
      <div class={`scene-frame ${cls}`}>
        {backdrop && <div class="scene-backdrop" aria-hidden="true">{backdrop}</div>}
        <div class="scene-body">{children}</div>
        {keyHints && keys.length > 0 && (
          <div class="keys-corner" aria-label="Keys">
            {keys.map((k) => <div class="keys-corner-row"><Key k={k.k} always /> <span>{k.label}</span></div>)}
            <div class="keys-corner-row muted"><Key k="?" always /> <span>How to play</span></div>
          </div>
        )}
        {showHowTo && <HowTo title={title} keys={guideKeys ?? keys} onClose={closeHowTo}>{howTo}</HowTo>}
        {paused && !showHowTo && (
          <Paused title={title} onResume={() => setPaused(false)} onHowTo={() => setShowHowTo(true)} />
        )}
      </div>
    </SceneContext.Provider>
  );
}

function HowTo({ title, keys, onClose, children }: { title: string; keys: SceneKey[]; onClose: () => void; children: ComponentChildren }) {
  useKeys("How to play", [{ keys: ["escape", "enter", "space", "?"], label: "Got it", run: onClose }], { modal: true });
  return (
    <div class="overlay">
      <div class="card howto pop">
        <div class="eyebrow">How to play</div>
        <h2 class="display">{title}</h2>
        <div class="howto-text">{children}</div>
        <div class="howto-keys">
          {keys.map((k) => <div class="keys-corner-row"><Key k={k.k} always /> <span>{k.label}</span></div>)}
        </div>
        <button class="primary" onClick={onClose}>Got it <Key k="enter" always /></button>
        <p class="muted small">Press <Key k="?" always /> any time to see this again.</p>
      </div>
    </div>
  );
}

function Paused({ title, onResume, onHowTo }: { title: string; onResume: () => void; onHowTo: () => void }) {
  useKeys("Paused", [
    { keys: ["escape", "space", "enter"], label: "Resume", run: onResume },
    { keys: ["?"], label: "How to play", run: onHowTo },
    { keys: ["m"], label: "Leave to the island", run: () => go("world") },
  ], { modal: true });
  return (
    <div class="overlay">
      <div class="card paused pop">
        <h2 class="display">Paused</h2>
        <p class="muted">{title}</p>
        <KeyButton k="escape" class="primary" onClick={onResume}>Resume</KeyButton>
        <KeyButton k="?" onClick={onHowTo}>How to play</KeyButton>
        <KeyButton k="m" class="ghost" onClick={() => go("world")}>Leave to the island</KeyButton>
      </div>
    </div>
  );
}
