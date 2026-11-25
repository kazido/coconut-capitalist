// The map: the places you can go. Each one opens its illustrated scene (pages/Location.tsx, GET /scenes).
import { useEffect, useState } from "preact/hooks";
import { get, LoggedOut } from "../api";
import { go } from "../router";
import { Key, useKeys } from "../ui/keys";

interface Place { id: string; name: string }

export function SeaMap({ onLoggedOut }: { onSailed?: () => void; onLoggedOut: () => void }) {
  const [places, setPlaces] = useState<Place[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    get<Place[]>("/scenes").then(setPlaces).catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setError(e.message)));
  }, []);
  useKeys("Map", (places ?? []).slice(0, 9).map((p, i) => ({ keys: [String(i + 1)], label: p.name, run: () => go("location", p.id) })));
  if (!places) return <div class="page-pad"><div class="card muted">{error ?? "Unrolling the map…"}</div></div>;
  return (
    <div class="page-pad">
      <h1 class="display">The map</h1>
      <div class="map-places">
        {places.map((p, i) => (
          <button class="map-place" onClick={() => go("location", p.id)}><Key k={String(i + 1)} /> {p.name}</button>
        ))}
      </div>
    </div>
  );
}
