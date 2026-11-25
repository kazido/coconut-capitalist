// The map: a menu of every area. Travel with its key; locked areas say why. Esc goes back to the area you are in.
import { useEffect, useState } from "preact/hooks";
import { get, LoggedOut, post } from "../api";
import { go } from "../router";
import type { Icon as IconData } from "../types";
import { Icon } from "../ui/Icon";
import { Key, useKeys } from "../ui/keys";

interface Place { id: string; name: string; icon: IconData; art: string[]; skills: string[]; here: boolean; reached: boolean; lock: string | null; can_travel: boolean }
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export function SeaMap({ onLoggedOut, onSailed }: { onSailed?: () => void; onLoggedOut: () => void }) {
  const [places, setPlaces] = useState<Place[] | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const load = () => get<Place[]>("/areas").then(setPlaces).catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setNote(e.message)));
  useEffect(() => { void load(); }, []);

  const pick = async (p: Place) => {
    if (p.here) return go("location", p.id);
    if (!p.can_travel) return setNote(`${p.name}: ${p.lock ?? "not yet"}.`);
    try {
      await post(`/areas/${p.id}/travel`);
      onSailed?.();
      go("location", p.id);
    } catch (e) {
      if (e instanceof LoggedOut) onLoggedOut(); else setNote((e as Error).message);
      void load();
    }
  };
  useKeys("Map", [
    ...(places ?? []).map((p, i) => ({ keys: [String(i + 1)], label: p.name, run: () => void pick(p) })),
    { keys: ["escape"], label: "Back to your area", run: () => go("location") },
  ]);
  if (!places) return <div class="page-pad"><div class="card muted">{note ?? "Unrolling the map…"}</div></div>;
  return (
    <div class="menu-page">
      <h1 class="display">The map</h1>
      <p class="menu-note muted">{note ?? "Pick an area to travel to."}</p>
      <div class="menu-list">
        {places.map((p, i) => (
          <button class={`menu-row ${p.here ? "here" : ""} ${p.can_travel || p.here ? "" : "locked"}`} onClick={() => void pick(p)}>
            <Icon art={p.art} icon={p.icon} size={40} />
            <span class="menu-label">{p.name}<small>{[...new Set(p.skills)].map((s) => cap(s) + (s === "combat" ? " (paused)" : "")).join(", ")}</small></span>
            <span class="menu-state">{p.here ? "You are here" : p.lock ?? (p.reached ? "Free trip" : "Ready")}</span>
            <Key k={String(i + 1)} />
          </button>
        ))}
      </div>
    </div>
  );
}
