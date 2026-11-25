// The Map hub, the home page. For now: the area you are in and a door to each skill it has (Phase 2 turns this into the real
// world map with islands, sailing and discovery). Number keys open the doors.
import { useEffect, useRef } from "preact/hooks";
import { go } from "../router";
import { SKILLS, skillInfo } from "../skills";
import type { Me } from "../types";
import { Icon } from "../ui/Icon";
import { Key, useKeys } from "../ui/keys";
import { popIn } from "../ui/motion";

export function MapHub({ me }: { me: Me | null }) {
  const doors = useRef<HTMLDivElement>(null);
  const skills = me?.area.skills ?? [];
  // Skills already rebuilt for the app but found in another area still get a door (their page says where they open).
  const elsewhere = Object.values(SKILLS).filter((s) => s.page && !skills.includes(s.id)).map((s) => ({ ...s, away: true }));
  const all = [
    ...skills.map((id) => ({ ...skillInfo(id), away: false })),
    ...elsewhere,
    { id: "inventory", name: "Inventory", art: ["ui_bag"], glyph: "🎒", page: "inventory" as const, away: false },
  ].map((door, i) => ({ ...door, key: String(i + 1) }));

  useEffect(() => {
    doors.current?.querySelectorAll(".door").forEach((el, i) => popIn(el, i * 50));
  }, [me?.area.id]);

  useKeys("Map", [
    { keys: ["enter"], label: "Explore the island", run: () => go("world") },
    ...all.filter((d) => d.page).map((d) => ({ keys: [d.key], label: `Go to ${d.name}`, run: () => go(d.page!) })),
  ]);

  if (!me) return <div class="card muted">Finding where you are…</div>;
  const level = (id: string) => me.skills.find((s) => s.skill === id)?.level ?? 1;

  return (
    <div class="map page-pad" style={{ "--area": `var(--area-${me.area.id}, var(--accent))` }}>
      <section class="area-hero">
        <Icon art={me.area.art} icon={me.area.icon} size={128} class="area-art" />
        <div>
          <div class="eyebrow">You are in</div>
          <h1 class="display">{me.area.name}</h1>
          <p class="lead">{me.area.description}</p>
          <button class="primary big" onClick={() => go("world")}>Explore the island <Key k="enter" /></button>
        </div>
      </section>

      <h2 class="display section-title">Things to do here</h2>
      <div class="doors" ref={doors}>
        {all.map((d) => {
          const ready = !!d.page;
          const isSkill = d.id !== "inventory";
          return (
            <button class={`door ${ready ? "" : "soon"}`} disabled={!ready} onClick={() => d.page && go(d.page)}
              title={ready ? `${d.name} (${d.key})` : `${d.name} is being rebuilt for the app`}>
              <Icon art={d.art} icon={{ url: null, text: d.glyph }} size={72} />
              <span class="door-name display">{d.name}</span>
              <span class="door-sub">
                {!isSkill ? "Your pack" : !ready ? "Coming to the app soon" : d.away ? `Level ${level(d.id)} · in another area` : `Level ${level(d.id)}`}
              </span>
              {ready && <span class="door-key"><Key k={d.key} /></span>}
            </button>
          );
        })}
      </div>
      {skills.length === 0 && <p class="muted">There is nothing to do in this area yet.</p>}
      <p class="muted small hint-line">The sea, the other islands and their secrets come to this map later. Sail between areas on Discord for now.</p>
    </div>
  );
}
