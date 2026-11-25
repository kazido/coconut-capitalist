// The bar across the top: where you are, your bits and levels, and the ways around (each with its key).
import { go, type Route } from "./router";
import { skillInfo } from "./skills";
import type { Me } from "./types";
import { Icon } from "./ui/Icon";
import { Key } from "./ui/keys";

const SHOWN = ["mining", "fishing", "foraging", "farming"];

export function TopBar({ me, route, chatOpen, unread, onChat, onKeys, onLogOut }: {
  me: Me | null; route: Route; chatOpen: boolean; unread: number; onChat: () => void; onKeys: () => void; onLogOut: () => void;
}) {
  const nav = (page: Route["page"], label: string, art: string[], k?: string) => (
    <button class={`nav ${route.page === page ? "active" : ""}`} onClick={() => go(page)}>
      <Icon art={art} size={24} /> {label} {k && <Key k={k} />}
    </button>
  );
  return (
    <header class="topbar" style={me ? { "--area": `var(--area-${me.area.id}, var(--accent))` } : undefined}>
      <button class="brand display" onClick={() => go("world")} title="Back to the island (Esc)">Coconut Capitalist</button>
      {me && (
        <div class="area-pill" title={me.area.description}>
          <Icon art={me.area.art} icon={me.area.icon} size={24} /> {me.area.name}
        </div>
      )}
      <nav class="navs">
        {nav("world", "Island", ["ui_home"])}
        {nav("map", "Sea map", ["ui_compass", "ui_home"], "m")}
        {nav("inventory", "Inventory", ["ui_bag"], "i")}
        {me?.dev && (
          <button class={`nav ${route.page === "dev" ? "active" : ""}`} onClick={() => go("dev")} title="Dev tools (dev account only)">
            🛠️ Dev <Key k="`" />
          </button>
        )}
      </nav>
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
        <button class={`ghost small ${chatOpen ? "on" : ""}`} onClick={onChat} title="Chat (Tab)">
          💬 <span class="wide-only">Chat</span> {unread > 0 && <span class="badge">{unread}</span>} <Key k="tab" />
        </button>
        <button class="ghost small" onClick={onKeys} title="Keys (?)"><span class="wide-only">Keys</span> <Key k="?" always /></button>
        <button class={`ghost small ${route.page === "settings" ? "on" : ""}`} onClick={() => go("settings")} title="Settings">⚙️</button>
        <button class="ghost small" onClick={onLogOut} title={`Logged in as ${me?.username ?? ""}`}>Log out</button>
      </div>
    </header>
  );
}
