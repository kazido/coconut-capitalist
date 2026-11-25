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

export function TopBar({ me, unread, onKeys, onLogOut }: {
  me: Me | null; unread: number; onKeys: () => void; onLogOut: () => void;
  onMenu?: () => void; onChat?: () => void; // unused: Tab opens the menu and Enter opens chat
}) {
  return (
    <header class="topbar" style={me ? { "--area": `var(--area-${me.area.id}, var(--accent))` } : undefined}>
      <div class="topbar-start">
        <button class="brand display" onClick={() => go("world")} title="Back to the island (Esc)">Coconut Capitalist</button>
      </div>
      {me ? (
        <div class="stats">
          <span class="stat bits" title="Bits"><Icon art={["ui_coconut"]} icon={{ url: null, text: "💸" }} size={22} /> <b class="num">{me.bits.toLocaleString()}</b></span>
          {SHOWN.map((id) => <SkillPill key={id} id={id} skill={me.skills.find((x) => x.skill === id)} />)}
        </div>
      ) : <span />}
      <div class="topbar-end">
        {me && (
          <div class="area-pill" title={me.area.description}>
            <Icon art={me.area.art} icon={me.area.icon} size={24} /> {me.area.name}
          </div>
        )}
        {unread > 0 && <span class="chat-mark" title={`${unread} unread chat (Enter)`}><Icon art={["ui_sq_red"]} icon={{ url: null, text: "●" }} size={10} /><b class="num">{unread}</b></span>}
        <button class="tb-icon" onClick={onKeys} title="Keys (?)"><Icon art={["ui_key"]} icon={{ url: null, text: "⌨" }} size={22} /><Key k="?" always /></button>
        <button class="tb-icon" onClick={onLogOut} title={`Log out ${me?.username ?? ""}`}><Icon art={["ui_door"]} icon={{ url: null, text: "🚪" }} size={22} /></button>
      </div>
    </header>
  );
}
