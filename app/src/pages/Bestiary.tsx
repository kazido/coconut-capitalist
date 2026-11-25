// The Bestiary tab of the sidebar: foes you have met as compact rows (sprite, name, kills); a click opens the detail panel beside the
// sidebar with its numbers, where it lives and what it drops. `openBestiary(id)` (Sidebar.tsx) opens a foe directly.
import { useEffect, useState } from "preact/hooks";
import { get, LoggedOut } from "../api";
import { openSidebar, PageHead, stepPage, useFitRows, usePaged } from "../Sidebar";
import type { Icon as IconData } from "../types";
import { DetailPanel } from "../ui/DetailPanel";
import { Icon } from "../ui/Icon";

interface Foe {
  id: string; name: string; icon: IconData; art: string[]; boss: boolean; kills: number;
  hp: number; shield: number; attack: number; speed: number;
  zones: { id: string; name: string }[]; drops: { name: string; chance: number }[];
}

export function Bestiary({ want, onLoggedOut }: { want: string | null; onLoggedOut: () => void }) {
  const [foes, setFoes] = useState<Foe[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { get<Foe[]>("/bestiary").then(setFoes).catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setError(e.message))); }, []);
  const list = foes ?? [];
  const [listRef, rows] = useFitRows();
  const shown = usePaged(list, rows);
  // jump to the page of the foe we were asked to open
  useEffect(() => { const i = list.findIndex((f) => f.id === want); if (i >= 0) stepPage(Math.floor(i / rows) - shown.page); }, [foes, want, rows]);
  const current = list.find((f) => f.id === want) ?? shown.items[0] ?? null;
  return (
    <div class="inv">
      <PageHead title="Bestiary" />
      {error && <div class="card muted">{error}</div>}
      {foes && !foes.length && <div class="card muted">No foes met yet.</div>}
      <div class="row-list" ref={listRef} role="listbox" aria-label="Foes">
        <div class="list-row list-head muted small foe-row"><span /><span>Foe</span><span>Slain</span></div>
        {shown.items.map((f) => (
          <button class={`list-row foe-row ${f.id === current?.id ? "selected" : ""}`} onClick={() => openSidebar("bestiary", f.id)} role="option" aria-selected={f.id === current?.id}>
            <Icon art={f.art} icon={f.icon} size={28} />
            <span class="list-name">{f.name}{f.boss ? " (boss)" : ""}</span>
            <span class="num muted">{f.kills || "-"}</span>
          </button>
        ))}
      </div>
      {current && (
        <DetailPanel title={current.name} art={current.art} icon={current.icon}>
          <div class="foe-stats">
            <span>HP <b class="num">{current.hp}</b></span>
            {current.shield > 0 && <span>Shield <b class="num">{current.shield}</b></span>}
            <span>Attack <b class="num">{current.attack}</b></span>
            <span>Speed <b class="num">{current.speed}</b></span>
          </div>
          <div class="small"><span class="muted">Lives in:</span> {current.zones.map((z) => z.name).join(", ") || "?"}</div>
          <div class="small muted">Drops:</div>
          <ul class="foe-drops small">
            {current.drops.slice(0, 12).map((d) => <li><span>{d.name}</span> <span class="num">{d.chance}%</span></li>)}
            {!current.drops.length && <li class="muted">Nothing</li>}
          </ul>
        </DetailPanel>
      )}
    </div>
  );
}
