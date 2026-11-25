// The Bestiary tab of the sidebar: foes you have met (sprite + name); open one for its numbers, where it lives and what it drops.
import { useEffect, useState } from "preact/hooks";
import { get, LoggedOut } from "../api";
import { stepPage, usePaged } from "../Sidebar";
import type { Icon as IconData } from "../types";
import { Icon } from "../ui/Icon";

interface Foe {
  id: string; name: string; icon: IconData; art: string[]; boss: boolean; kills: number;
  hp: number; shield: number; attack: number; speed: number;
  zones: { id: string; name: string }[]; drops: { name: string; chance: number }[];
}

export function Bestiary({ want, onLoggedOut }: { want: string | null; onLoggedOut: () => void }) {
  const [foes, setFoes] = useState<Foe[] | null>(null);
  const [open, setOpen] = useState<string | null>(want);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { get<Foe[]>("/bestiary").then(setFoes).catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setError(e.message))); }, []);
  useEffect(() => { if (want) setOpen(want); }, [want]);
  const list = foes ?? [];
  const shown = usePaged(list, 5);
  // jump to the page of the foe we were asked to open
  useEffect(() => { const i = list.findIndex((f) => f.id === want); if (i >= 0) stepPage(Math.floor(i / 5) - shown.page); }, [foes, want]);
  return (
    <div class="page-pad bestiary">
      <h1 class="display">Bestiary</h1>
      {error && <div class="card muted">{error}</div>}
      {foes && !foes.length && <div class="card muted">No foes met yet.</div>}
      <div class="foe-list">
        {shown.items.map((f) => (
          <section class={`foe card ${open === f.id ? "open" : ""}`} id={`foe-${f.id}`}>
            <button class="foe-head" onClick={() => setOpen(open === f.id ? null : f.id)} aria-expanded={open === f.id}>
              <Icon art={f.art} icon={f.icon} size={48} />
              <span class="foe-name display">{f.name}{f.boss ? " (boss)" : ""}</span>
              <span class="muted small">{f.kills ? `${f.kills} slain` : "unmet"}</span>
            </button>
            {open === f.id && (
              <div class="foe-body">
                <div class="foe-stats">
                  <span>HP <b class="num">{f.hp}</b></span>
                  {f.shield > 0 && <span>Shield <b class="num">{f.shield}</b></span>}
                  <span>Attack <b class="num">{f.attack}</b></span>
                  <span>Speed <b class="num">{f.speed}</b></span>
                </div>
                <div class="small"><span class="muted">Lives in:</span> {f.zones.map((z) => z.name).join(", ") || "?"}</div>
                <div class="small muted">Drops:</div>
                <ul class="foe-drops small">
                  {f.drops.map((d) => <li><span>{d.name}</span> <span class="num">{d.chance}%</span></li>)}
                  {!f.drops.length && <li class="muted">Nothing</li>}
                </ul>
              </div>
            )}
          </section>
        ))}
      </div>
    </div>
  );
}
