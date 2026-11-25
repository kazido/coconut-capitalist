// The bar across the top, kept slim: where you are, your bits and levels, the menu (Tab) and chat (Enter).
import { useEffect, useRef } from "preact/hooks";
import { go } from "./router";
import { settings } from "./settings";
import { skillInfo } from "./skills";
import "./topbar.css";
import type { Me, Skill } from "./types";
import { Icon } from "./ui/Icon";
import { Key } from "./ui/keys";
import { floatUp } from "./ui/motion";

const SHOWN = ["mining", "fishing", "foraging", "farming"];

/** One skill's level + bar. When xp rises between refreshes it pulses and floats a "+N" (a stronger pulse on a level-up). */
function SkillPill({ id, skill }: { id: string; skill: Skill | undefined }) {
  const info = skillInfo(id);
  const el = useRef<HTMLSpanElement>(null);
  const prev = useRef<Skill | undefined>(skill);
  useEffect(() => {
    const before = prev.current;
    prev.current = skill;
    const node = el.current;
    if (!before || !skill || !node || skill.xp <= before.xp || settings().lowEffects) return;
    const up = skill.level > before.level;
    floatUp(`+${Math.round(skill.xp - before.xp).toLocaleString()}`, node, { color: "var(--good)", big: up });
    node.classList.remove("gain", "levelup");
    void node.offsetWidth; // restart the animation if it is already running
    node.classList.add(up ? "levelup" : "gain");
  }, [skill?.xp, skill?.level]);
  return (
    <span ref={el} class="skill-pill stat level" title={`${info.name} level ${skill?.level ?? 1}`}
      onAnimationEnd={() => el.current?.classList.remove("gain", "levelup")}>
      <Icon art={info.art} icon={{ url: null, text: info.glyph }} size={22} />
      <b class="num">{skill?.level ?? 1}</b>
      <i class="level-bar"><i style={{ width: `${Math.round((skill?.progress ?? 0) * 100)}%` }} /></i>
    </span>
  );
}

export function TopBar({ me, unread, onMenu, onChat, onKeys, onLogOut }: {
  me: Me | null; unread: number; onMenu: () => void; onChat: () => void; onKeys: () => void; onLogOut: () => void;
}) {
  return (
    <header class="topbar" style={me ? { "--area": `var(--area-${me.area.id}, var(--accent))` } : undefined}>
      <button class="brand display" onClick={() => go("world")} title="Back to the island (Esc)">Coconut Capitalist</button>
      {me && (
        <div class="area-pill" title={me.area.description}>
          <Icon art={me.area.art} icon={me.area.icon} size={24} /> {me.area.name}
        </div>
      )}
      {me && (
        <div class="stats">
          <span class="stat" title="Bits"><Icon art={["ui_coconut"]} icon={{ url: null, text: "💸" }} size={22} /> <b class="num">{me.bits.toLocaleString()}</b></span>
          {SHOWN.map((id) => <SkillPill key={id} id={id} skill={me.skills.find((x) => x.skill === id)} />)}
        </div>
      )}
      <div class="topbar-end">
        <button class="tb-btn" onClick={onMenu} title="The menu: inventory, skills, sea map, settings (Tab)">Menu <Key k="tab" /></button>
        <button class="tb-btn" onClick={onChat} title="Chat (Enter)">
          Chat {unread > 0 && <span class="badge">{unread}</span>} <Key k="enter" />
        </button>
        <button class="tb-btn" onClick={onKeys} title="Keys (?)">Keys <Key k="?" always /></button>
        <button class="tb-btn" onClick={onLogOut} title={`Logged in as ${me?.username ?? ""}`}>Log out</button>
      </div>
    </header>
  );
}
