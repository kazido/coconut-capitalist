// An area page (GET /areas/{id}, built from configs/areas.toml + locations.toml): the area's art and name, then one section per
// skill the area hosts, each listing its named locations with their level and why one is shut. Picking an open one starts that skill
// THERE: mining runs in place over the panel (SceneMining), fishing opens the Fishing page on that water, foraging and farming say
// "soon". Esc / M go to the Map. The id "here" means the area the player is in.
import { useEffect, useState } from "preact/hooks";
import { get, LoggedOut } from "../api";
import { go } from "../router";
import type { Icon as IconData } from "../types";
import { Icon } from "../ui/Icon";
import { Key, useKeys } from "../ui/keys";
import { Battle } from "./Battle";
import { SceneMining } from "./SceneMining";
import "../location.css";

interface Loc { id: string; name: string; icon: IconData; art: string[]; min_level: number; lock: string | null }
interface Section { skill: string; paused: boolean; gate: string | null; locations: Loc[] }
interface Area { id: string; name: string; icon: IconData; art: string[]; description: string; here: boolean; sections: Section[] }

const SOON = new Set(["foraging", "farming"]);
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export function Location({ id, onBanked, onLoggedOut, me }: { id: string; me?: unknown; onBanked: () => void; onLoggedOut: () => void }) {
  const [area, setArea] = useState<Area | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mining, setMining] = useState<string | null>(null); // the mine being worked
  const [battle, setBattle] = useState<string | null>(null); // the combat zone being fought in (tile battle, pages/Battle.tsx)
  const [note, setNote] = useState<string | null>(null);
  const load = () => {
    const fail = (e: Error) => (e instanceof LoggedOut ? onLoggedOut() : setError(e.message));
    const find = id === "here" ? get<{ id: string; here: boolean }[]>("/areas").then((l) => l.find((a) => a.here)?.id ?? "slime_hill") : Promise.resolve(id);
    find.then((real) => get<Area>(`/areas/${encodeURIComponent(real)}`)).then(setArea).catch(fail);
  };
  useEffect(load, [id, (me as { area?: { id: string } } | null)?.area?.id]);

  const rows = (area?.sections ?? []).flatMap((s) => s.locations.map((l) => ({ skill: s.skill, loc: l })));
  const open = (skill: string, l: Loc) => {
    if (mining || battle) return;
    setNote(null);
    if (l.lock) return setNote(`${l.name}: ${l.lock}.`);
    if (skill === "mining") setMining(l.id);
    else if (skill === "combat") setBattle(l.id);
    else if (skill === "fishing") go("fishing", l.id);
    else setNote(`${cap(skill)} is coming soon.`);
  };
  useKeys("Area", [
    ...rows.slice(0, 9).map((r, i) => ({ keys: [String(i + 1)], label: r.loc.name, run: () => open(r.skill, r.loc) })),
    { keys: ["m", "escape"], label: "Map", run: () => go("map") },
  ], { active: !mining && !battle });

  if (!area) return <div class="page-pad"><div class="card muted">{error ?? "Looking around…"}</div></div>;
  let n = 0;
  return (
    <div class={`menu-page ${battle ? "fighting" : ""}`}>
      <div class="area-head">
        <Icon art={area.art} icon={area.icon} size={64} />
        <div><h1 class="display">{area.name}</h1><p class="muted">{area.description}</p></div>
      </div>
      <p class="menu-note muted">{note ?? error ?? (area.here ? "Pick a place to work." : "You are not here: travel from the Map.")}</p>
      <div class="menu-list">
        {area.sections.map((s) => (
          <section class="area-skill" key={s.skill}>
            <h2 class="area-skill-name">{cap(s.skill)}</h2>
            {s.locations.map((l) => {
              const key = ++n;
              const soon = SOON.has(s.skill);
              return (
                <button class={`menu-row ${l.lock || soon ? "locked" : ""}`} key={l.id} onClick={() => open(s.skill, l)}>
                  <Icon art={l.art} icon={l.icon} size={40} />
                  <span class="menu-label">{l.name}<small>{s.skill === "combat" ? "Explore" : cap(s.skill)} {l.min_level}</small></span>
                  <span class="menu-state">{l.lock ?? (soon ? "Soon" : "")}</span>
                  {key <= 9 ? <Key k={String(key)} /> : <span />}
                </button>
              );
            })}
          </section>
        ))}
      </div>
      {battle && (
        <div class="menu-over">
          <Battle zone={battle} onExit={(banked) => { setBattle(null); if (banked) onBanked(); }} onLoggedOut={onLoggedOut} />
        </div>
      )}
      {mining && (
        <div class="menu-over">
          <SceneMining location={mining} onBanked={onBanked} onLoggedOut={onLoggedOut} onExit={() => setMining(null)} rockEl={() => document.querySelector(".menu-over")} />
        </div>
      )}
    </div>
  );
}
