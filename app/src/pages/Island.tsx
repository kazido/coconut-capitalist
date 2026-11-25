// The island you are on: ONE painted scene with spots you pick (docs/plans/app-islands.md). No walking: a number key or a click opens
// a spot: a skill's screen, a station panel, a person's talk box, or the sea map from the dock. The scene's layers are painted by
// scripts/make_islands.py (app/public/art/islands/<area>/); the clouds drift and the sea sparkles (not with Low effects).
import { useEffect, useRef, useState } from "preact/hooks";
import { get, LoggedOut } from "../api";
import { go } from "../router";
import { type SceneKey, SceneFrame } from "../scenes/SceneFrame";
import { useSettings } from "../settings";
import type { Item } from "../types";
import { useFade } from "../ui/fade";
import { Icon } from "../ui/Icon";
import { Key, useKeys } from "../ui/keys";
import { Dialogue } from "../world/Dialogue";
import { StationPanel } from "../world/Stations";
import { CHAR_H, CHAR_W } from "../world/tiles";

interface Spot {
  id: string; kind: string; name: string; key: string; x: number; y: number; w: number; h: number;
  npc?: { id: string; name: string; lines: string[] };
}
interface ToolSlot { skill: string; tool: (Item & { power: number; quality: string | null }) | null }
interface IslandView {
  area: { id: string; name: string; description: string };
  island: { id: string; name: string; width: number; height: number; spots: Spot[] } | null;
  tools: ToolSlot[];
}

const art = (area: string, layer: string) => `${import.meta.env.BASE_URL}art/islands/${area}/${layer}.png`;
const charArt = (id: string) => `${import.meta.env.BASE_URL}art/chars/${id}.png`;
/** Skill spots open these screens (the grove's own screen is the next step of the plan). */
const SKILL_PAGE: Record<string, "fishing" | "mine" | null> = { fishing: "fishing", mining: "mine", foraging: null };

const HOW_TO = (
  <>
    <p>This is your island. Pick a spot to go there: a number key, or click it.</p>
    <p>The pond, the grove and the quarry are where you fish, chop and mine. The farm, the anvil and the workbench are your stations.
      Talk to the people. The dock takes you to the sea map.</p>
    <p><b>Tab</b> opens the menu (inventory, skills, sea map, settings). <b>Enter</b> talks in the chat on the right.</p>
  </>
);

export function Island({ active = true, onBanked, onLoggedOut }: { active?: boolean; onBanked: () => void; onLoggedOut: () => void }) {
  const { lowEffects } = useSettings();
  const [view, setView] = useState<IslandView | null>(null);
  const [note, setNote] = useState<{ text: string; bad?: boolean } | null>(null);
  const [talk, setTalk] = useState<{ name: string; lines: string[]; i: number; portrait: string } | null>(null);
  const [station, setStation] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const [talkShown, talkLeaving] = useFade(talk);
  const [stationShown, stationLeaving] = useFade(station);
  const [noteShown, noteLeaving] = useFade(note);
  const host = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(3);

  const load = () => get<IslandView>("/island").then(setView).catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setNote({ text: e.message, bad: true })));
  useEffect(() => { if (active) load(); }, [active]); // (again on coming back: after sailing, smithing a tool...)

  // the scene at a whole-number scale that fits (crisp pixels), or smaller than 1x on a tiny window
  const island = view?.island;
  useEffect(() => {
    if (!host.current || !island) return;
    const fit = () => {
      const box = host.current!;
      const s = Math.min(box.clientWidth / island.width, box.clientHeight / island.height);
      setScale(s >= 2 ? Math.floor(s) : s);
    };
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(host.current);
    return () => ro.disconnect();
  }, [island?.id]);

  const open = (spot: Spot) => {
    setNote(null);
    if (spot.kind.startsWith("skill:")) {
      const page = SKILL_PAGE[spot.kind.slice(6)];
      if (page) go(page);
      else setNote({ text: `${spot.name} opens in the next update.` });
    } else if (spot.kind.startsWith("npc:") && spot.npc) {
      setTalk({ name: spot.npc.name, lines: spot.npc.lines, i: 0, portrait: `npc_${spot.npc.id}` });
    } else if (spot.kind === "dock") go("map");
    else setStation(spot.kind);
  };

  const spots = island?.spots ?? [];
  useKeys("Island", spots.map((s) => ({ keys: [s.key], label: s.name, run: () => open(s) })), { active: active && !talk && !station });
  const keys: SceneKey[] = spots.filter((s) => !s.kind.startsWith("npc:")).map((s) => ({ k: s.key, label: s.name }));

  return (
    <SceneFrame id="island" title={island?.name ?? "Island"} howTo={HOW_TO} keys={keys} pausable={false} active={active} class="island">
      <div class="island-view" ref={host}>
        {view && !island && (
          <div class="card island-empty">
            <h2 class="display">{view.area.name}</h2>
            <p>{view.area.description}</p>
            <p class="muted">Nobody has painted this island yet.</p>
            <button class="primary" onClick={() => go("map")}>Back to the sea map</button>
          </div>
        )}
        {island && view && (
          <div class={`island-stage ${lowEffects ? "calm" : ""}`} style={{ width: `${island.width * scale}px`, height: `${island.height * scale}px` }}>
            <img class="island-layer" src={art(island.id, "back")} alt="" />
            <div class="island-clouds" style={{ backgroundImage: `url(${art(island.id, "clouds")})`, backgroundSize: `${island.width * 2 * scale}px ${island.height * scale}px`,
              "--drift": `-${island.width * 2 * scale}px` }} />
            <img class="island-layer island-glint" src={art(island.id, "glint")} alt="" />
            <img class="island-layer" src={art(island.id, "island")} alt={`${island.name}: ${view.area.description}`} />
            {spots.filter((s) => s.npc).map((s) => (
              <div class="island-person" style={{
                left: `${(s.x + (s.w - CHAR_W) / 2) * scale}px`, top: `${(s.y + s.h - CHAR_H) * scale}px`,
                width: `${CHAR_W * scale}px`, height: `${CHAR_H * scale}px`,
                backgroundImage: `url(${charArt(s.npc!.id)})`, backgroundSize: `${CHAR_W * 4 * scale}px ${CHAR_H * 4 * scale}px`,
              }} />
            ))}
            {spots.map((s) => (
              <button class={`island-spot ${hover === s.id ? "on" : ""} ${s.npc ? "person" : ""}`} aria-label={`${s.name} (${s.key})`}
                style={{ left: `${s.x * scale}px`, top: `${s.y * scale}px`, width: `${s.w * scale}px`, height: `${s.h * scale}px` }}
                onClick={() => open(s)} onMouseEnter={() => setHover(s.id)} onMouseLeave={() => setHover(null)}
                onFocus={() => setHover(s.id)} onBlur={() => setHover(null)}>
                <span class="island-spot-label"><Key k={s.key} always /> {s.name}</span>
              </button>
            ))}
          </div>
        )}
      </div>
      <div class="island-hud">
        <div class="world-title display">{island?.name ?? view?.area.name ?? ""}</div>
        {noteShown && <div class={`world-note ${noteShown.bad ? "error-text" : ""} ${noteLeaving ? "fade-out" : "fade-in"}`} onClick={() => setNote(null)}>{noteShown.text}</div>}
      </div>
      <div class="world-tools" aria-label="Tools you hold">
        {(view?.tools ?? []).map((t) => (
          <div class={`world-tool ${t.tool ? "" : "none"}`} title={t.tool ? `${t.tool.name} · power ${t.tool.power}${t.tool.quality ? ` · ${t.tool.quality}` : ""}` : `No ${t.skill} tool`}>
            {t.tool ? <Icon art={t.tool.art} icon={t.tool.icon} size={36} /> : <span class="muted">–</span>}
            <span class="world-tool-skill">{t.skill}</span>
            {t.tool && <span class="world-tool-power num">{t.tool.power}</span>}
          </div>
        ))}
      </div>
      {talkShown && (
        <Dialogue key={`${talkShown.name}:${talkShown.i}`} leaving={talkLeaving} name={talkShown.name} portrait={talkShown.portrait}
          line={talkShown.lines[talkShown.i]} last={talkShown.i + 1 >= talkShown.lines.length} typing={!lowEffects}
          onNext={() => setTalk((t) => (t && t.i + 1 < t.lines.length ? { ...t, i: t.i + 1 } : null))} onClose={() => setTalk(null)} />
      )}
      {stationShown && (
        <StationPanel kind={stationShown} leaving={stationLeaving} onClose={() => setStation(null)} onLoggedOut={onLoggedOut}
          onChanged={() => { onBanked(); load(); }} />
      )}
    </SceneFrame>
  );
}
