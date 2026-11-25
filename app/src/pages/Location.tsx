// A location as ONE illustrated point-and-click scene (configs/scenes.toml, GET /scenes/{id}): clickable spots, no walking. The rock
// face starts mining IN the scene (SceneMining.tsx); Esc climbs out. Art: public/art/scenes/<scene>/bg.png and <spot id>.png when they
// exist (pixelated, whole-pixel scale), else a placeholder of CSS layers in palette colours. A fixed 320x180 grid at 3x.
import { useEffect, useRef, useState } from "preact/hooks";
import { get, LoggedOut } from "../api";
import { go } from "../router";
import type { Me } from "../types";
import { Key, useKeys } from "../ui/keys";
import { Dialogue } from "../world/Dialogue";
import { SceneMining } from "./SceneMining";
import "../location.css";

interface Spot {
  id: string; label: string; key: string; x: number; y: number; w: number; h: number; action: string;
  unlock_skill: string; unlock_level: number; npc?: { id: string; name: string; lines: string[] };
}
interface Scene { id: string; name: string; width: number; height: number; spots: Spot[] }

const SCALE = 3;
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export function Location({ id, me, onBanked, onLoggedOut }: { id: string; me: Me | null; onBanked: () => void; onLoggedOut: () => void }) {
  const [scene, setScene] = useState<Scene | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mining, setMining] = useState(false);
  const [art, setArt] = useState<{ bg: boolean; missing: Set<string> }>({ bg: true, missing: new Set() }); // art files that failed to load
  const stage = useRef<HTMLDivElement>(null);
  const [talk, setTalk] = useState<{ spot: Spot; line: number; leaving: boolean } | null>(null);
  const [note, setNote] = useState<string | null>(null);
  useEffect(() => {
    get<Scene>(`/scenes/${encodeURIComponent(id)}`).then(setScene).catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setError(e.message)));
  }, [id]);

  const level = (skill: string) => me?.skills.find((s) => s.skill === skill)?.level ?? 1;
  const isLocked = (s: Spot) => s.action === "locked" || (s.unlock_level > 0 && level(s.unlock_skill) < s.unlock_level);
  const open = (s: Spot) => {
    if (mining) return;
    setNote(null);
    if (isLocked(s)) return setNote(`${s.label} opens at ${cap(s.unlock_skill)} ${s.unlock_level}.`);
    if (s.action === "mine") setMining(true);
    else if (s.action === "sell") go("inventory"); // the Bag sells (S on an item)
    else if (s.action.startsWith("npc:") && s.npc) setTalk({ spot: s, line: 0, leaving: false });
  };
  const closeTalk = () => setTalk((t) => t && { ...t, leaving: true });
  useEffect(() => {
    if (!talk?.leaving) return;
    const t = setTimeout(() => setTalk(null), 180);
    return () => clearTimeout(t);
  }, [talk?.leaving]);

  useKeys("Scene", [
    ...(scene?.spots ?? []).map((s) => ({ keys: [s.key], label: s.label, run: () => open(s) })),
    { keys: ["m"], label: "Sea map", run: () => go("map") },
    { keys: ["tab"], label: "Menu", run: () => go("inventory") },
  ], { active: !mining && !talk });

  if (!scene) return <div class="page-pad"><div class="card muted">{error ?? "Walking up the hill…"}</div></div>;
  const rockSpot = scene.spots.find((s) => s.action === "mine");
  const w = scene.width * SCALE, h = scene.height * SCALE;
  return (
    <div class="loc">
      <div class="loc-head">
        <h1 class="display">{scene.name}</h1>
        <span class="muted">{note ?? "Pick a spot."} <Key k="m" /> Sea map</span>
      </div>
      <div class="loc-scene" ref={stage} style={{ width: `${w}px`, height: `${h}px` }}>
        {art.bg ? (
          <img class="loc-bg" src={`${import.meta.env.BASE_URL}art/scenes/${scene.id}/bg.png`} alt="" draggable={false} onError={() => setArt((a) => ({ ...a, bg: false }))} />
        ) : (
          <div class="loc-art" aria-hidden="true">
            <div class="loc-sky" />
            <div class="loc-hill far" />
            <div class="loc-hill near" />
            <div class="loc-rock" />
            <div class="loc-cart" />
            <div class="loc-miner" />
            <div class="loc-ground" />
          </div>
        )}
        {scene.spots.filter((s) => !art.missing.has(s.id)).map((s) => (
          <img class="loc-sprite" key={s.id} data-art={s.id} src={`${import.meta.env.BASE_URL}art/scenes/${scene.id}/${s.id}.png`} alt="" draggable={false}
            style={{ left: `${s.x}%`, top: `${s.y}%`, width: `${s.w}%`, height: `${s.h}%` }}
            onError={() => setArt((a) => ({ ...a, missing: new Set(a.missing).add(s.id) }))} />
        ))}
        {scene.spots.map((s) => (
          <button class={`loc-spot ${isLocked(s) ? "locked" : ""}`} key={s.id} onClick={() => open(s)}
            style={{ left: `${s.x}%`, top: `${s.y}%`, width: `${s.w}%`, height: `${s.h}%` }} aria-label={s.label}>
            <span class="loc-spot-tag"><Key k={s.key} /> {isLocked(s) && s.unlock_level > 0 ? `${cap(s.unlock_skill)} ${s.unlock_level}` : s.label}</span>
          </button>
        ))}
        {mining && rockSpot && (
          <SceneMining rect={rockSpot} onBanked={onBanked} onLoggedOut={onLoggedOut} onExit={() => setMining(false)}
            rockEl={() => stage.current?.querySelector(`.loc-rock, img[data-art="${rockSpot.id}"]`) ?? null} />
        )}
        {talk?.spot.npc && (
          <Dialogue name={talk.spot.npc.name} portrait="npc" line={talk.spot.npc.lines[talk.line]} last={talk.line >= talk.spot.npc.lines.length - 1}
            typing leaving={talk.leaving} onClose={closeTalk}
            onNext={() => (talk.line + 1 >= talk.spot.npc!.lines.length ? closeTalk() : setTalk({ ...talk, line: talk.line + 1 }))} />
        )}
      </div>
    </div>
  );
}
