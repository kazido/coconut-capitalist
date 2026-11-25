// The bar across the top, kept slim: where you are, your bits and levels, the menu (Tab) and chat (Enter).
import { go } from "./router";
import { skillInfo } from "./skills";
import type { Me } from "./types";
import { Icon } from "./ui/Icon";
import { Key } from "./ui/keys";

const SHOWN = ["mining", "fishing", "foraging", "farming"];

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
          {SHOWN.map((id) => {
            const skill = me.skills.find((x) => x.skill === id);
            const info = skillInfo(id);
            return (
              <span class="stat level" title={`${info.name} level ${skill?.level ?? 1}`}>
                <Icon art={info.art} icon={{ url: null, text: info.glyph }} size={22} />
                <b class="num">{skill?.level ?? 1}</b>
                <i class="level-bar"><i style={{ width: `${Math.round((skill?.progress ?? 0) * 100)}%` }} /></i>
              </span>
            );
          })}
        </div>
      )}
      <div class="topbar-end">
        <button class="primary small" onClick={onMenu} title="The menu: inventory, skills, sea map, settings (Tab)">Menu <Key k="tab" /></button>
        <button class="ghost small" onClick={onChat} title="Chat (Enter)">
          💬 {unread > 0 && <span class="badge">{unread}</span>} <Key k="enter" />
        </button>
        <button class="ghost small" onClick={onKeys} title="Keys (?)"><Key k="?" always /></button>
        <button class="ghost small" onClick={onLogOut} title={`Logged in as ${me?.username ?? ""}`}>Log out</button>
      </div>
    </header>
  );
}
