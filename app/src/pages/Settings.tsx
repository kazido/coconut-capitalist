// Settings: the server address, key hints, the low-effects switch, and the type sheet (pick the game's fonts).
import { ServerField } from "../App";
import { go } from "../router";
import { defaultSettings, updateSettings, useSettings } from "../settings";
import { Key } from "../ui/keys";
import { TypeSheet } from "./TypeSheet";

export function SettingsPage({ tab }: { tab: string | null }) {
  const current = tab === "type-sheet" ? "type-sheet" : "general";
  return (
    <div class="page-pad settings">
      <div class="row spread">
        <h1 class="display">Settings</h1>
        <div class="tabs-row">
          <button class={`tab ${current === "general" ? "active" : ""}`} onClick={() => go("settings", null, true)}>General</button>
          <button class={`tab ${current === "type-sheet" ? "active" : ""}`} onClick={() => go("settings", "type-sheet", true)}>Type sheet</button>
        </div>
      </div>
      {current === "general" ? <General /> : <TypeSheet />}
    </div>
  );
}

function General() {
  const s = useSettings();
  return (
    <div class="settings-list">
      <section class="card setting">
        <div>
          <h3>Game server</h3>
          <p class="muted small">Where the game runs. Your own computer is <code>{defaultSettings().apiUrl}</code>; a friend's server has its own address.</p>
        </div>
        <ServerField />
      </section>
      <Toggle title="Key hints" text={<>Show the little key caps on buttons, like <Key k="i" always />.</>}
        on={s.keyHints} set={(v) => updateSettings({ keyHints: v })} />
      <Toggle title="Low effects" text="No shaders, glows or big animations. Faster on older computers and calmer to look at. Nothing in the game is only visible with effects on."
        on={s.lowEffects} set={(v) => updateSettings({ lowEffects: v })} />
      <Toggle title="Sound effects" text="Chopping, mining, loot and menu sounds."
        on={s.sound} set={(v) => updateSettings({ sound: v })} />
      <p class="muted small">Press <Key k="?" always /> on any screen to see every key that works there.</p>
    </div>
  );
}

function Toggle({ title, text, on, set }: { title: string; text: preact.ComponentChildren; on: boolean; set: (v: boolean) => void }) {
  return (
    <section class="card setting">
      <div>
        <h3>{title}</h3>
        <p class="muted small">{text}</p>
      </div>
      <button class={`switch ${on ? "on" : ""}`} role="switch" aria-checked={on} onClick={() => set(!on)}>
        <span class="knob" /> {on ? "On" : "Off"}
      </button>
    </section>
  );
}
