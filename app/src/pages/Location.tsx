// An area as a menu (configs/scenes.toml, GET /scenes/{id}): one row per activity. Mine starts in-place mining over the panel
// (SceneMining.tsx); Fish opens the Fishing page; Forage and Farm say "soon" until their pages exist. Esc goes to the Map.
// The id "here" means the area the player is in.
import { useEffect, useState } from "preact/hooks";
import { get, LoggedOut } from "../api";
import { go } from "../router";
import type { Icon as IconData, Me } from "../types";
import { Icon } from "../ui/Icon";
import { Key, useKeys } from "../ui/keys";
import { Dialogue } from "../world/Dialogue";
import { SceneMining } from "./SceneMining";
import "../location.css";

interface Spot {
  id: string; label: string; art: string; key: string; action: string; unlock_skill: string; unlock_level: number;
  npc?: { id: string; name: string; lines: string[] };
}
interface Area { id: string; name: string; icon: IconData; art: string[]; description: string; spots: Spot[] }

const SOON = new Set(["forage", "farm"]);
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export function Location({ id, me, onBanked, onLoggedOut }: { id: string; me: Me | null; onBanked: () => void; onLoggedOut: () => void }) {
  const [area, setArea] = useState<Area | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mining, setMining] = useState(false);
  const [talk, setTalk] = useState<{ spot: Spot; line: number; leaving: boolean } | null>(null);
  const [note, setNote] = useState<string | null>(null);
  useEffect(() => {
    const fail = (e: Error) => (e instanceof LoggedOut ? onLoggedOut() : setError(e.message));
    const find = id === "here" ? get<{ id: string; here: boolean }[]>("/scenes").then((l) => l.find((a) => a.here)?.id ?? "slime_hill") : Promise.resolve(id);
    find.then((real) => get<Area>(`/scenes/${encodeURIComponent(real)}`)).then(setArea).catch(fail);
  }, [id, me?.area?.id]);

  const level = (skill: string) => me?.skills.find((s) => s.skill === skill)?.level ?? 1;
  const isLocked = (s: Spot) => s.action === "locked" || (s.unlock_level > 0 && level(s.unlock_skill) < s.unlock_level);
  const status = (s: Spot) => isLocked(s) ? `${cap(s.unlock_skill)} ${s.unlock_level}` : SOON.has(s.action) ? "Soon" : "";
  const open = (s: Spot) => {
    if (mining) return;
    setNote(null);
    if (isLocked(s)) return setNote(`${s.label} opens at ${cap(s.unlock_skill)} ${s.unlock_level}.`);
    if (SOON.has(s.action)) return setNote(`${s.label} is coming soon.`);
    if (s.action === "mine") setMining(true);
    else if (s.action === "fish") go("fishing");
    else if (s.action === "sell") go("inventory"); // the Bag sells (S on an item)
    else if (s.action.startsWith("npc:") && s.npc) setTalk({ spot: s, line: 0, leaving: false });
  };
  const closeTalk = () => setTalk((t) => t && { ...t, leaving: true });
  useEffect(() => {
    if (!talk?.leaving) return;
    const t = setTimeout(() => setTalk(null), 180);
    return () => clearTimeout(t);
  }, [talk?.leaving]);

  useKeys("Area", [
    ...(area?.spots ?? []).map((s) => ({ keys: [s.key], label: s.label, run: () => open(s) })),
    { keys: ["m", "escape"], label: "Map", run: () => go("map") },
  ], { active: !mining && !talk });

  if (!area) return <div class="page-pad"><div class="card muted">{error ?? "Looking around…"}</div></div>;
  return (
    <div class="menu-page">
      <h1 class="display">{area.name}</h1>
      <p class="menu-note muted">{note ?? area.description}</p>
      <div class="menu-list">
        {area.spots.map((s) => (
          <button class={`menu-row ${isLocked(s) || SOON.has(s.action) ? "locked" : ""}`} key={s.id} onClick={() => open(s)}>
            <Icon art={[s.art]} size={40} />
            <span class="menu-label">{s.label}</span>
            <span class="menu-state">{status(s)}</span>
            <Key k={s.key} />
          </button>
        ))}
        <button class="menu-row" onClick={() => go("map")}>
          <Icon art={["area_" + area.id]} icon={area.icon} size={40} />
          <span class="menu-label">Travel</span><span class="menu-state">Map</span><Key k="m" />
        </button>
      </div>
      {mining && (
        <div class="menu-over">
          <SceneMining onBanked={onBanked} onLoggedOut={onLoggedOut} onExit={() => setMining(false)} rockEl={() => document.querySelector(".menu-over")} />
        </div>
      )}
      {talk?.spot.npc && (
        <Dialogue name={talk.spot.npc.name} portrait="npc" line={talk.spot.npc.lines[talk.line]} last={talk.line >= talk.spot.npc.lines.length - 1}
          typing leaving={talk.leaving} onClose={closeTalk}
          onNext={() => (talk.line + 1 >= talk.spot.npc!.lines.length ? closeTalk() : setTalk({ ...talk, line: talk.line + 1 }))} />
      )}
    </div>
  );
}
