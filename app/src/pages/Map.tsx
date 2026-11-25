// The sea map: every island, where you are, and sailing between them (cococap/api/player.py /sea). It opens over the island (M, or the
// dock); an island you have reached is free to sail back to, the next new one needs its ship tier and burns its fuel.
import { useEffect, useState } from "preact/hooks";
import { get, LoggedOut, post } from "../api";
import { go } from "../router";
import type { Icon as IconData } from "../types";
import { Icon } from "../ui/Icon";
import { KeyButton } from "../ui/keys";

interface Island {
  id: string; name: string; icon: IconData; art: string[]; description: string;
  here: boolean; reached: boolean; next: boolean; needs: string[]; has_map: boolean;
}
interface Sea { islands: Island[]; ship: { tier: number; max_tier: number } }

let lastSea: Sea | null = null; // shown at once next time (then refreshed), so the tab never flashes "loading"

export function SeaMap({ onSailed, onLoggedOut }: { onSailed: () => void; onLoggedOut: () => void }) {
  const [sea, setSeaState] = useState<Sea | null>(lastSea);
  const setSea = (s: Sea) => { lastSea = s; setSeaState(s); };
  const [note, setNote] = useState<{ text: string; bad?: boolean } | null>(null);
  useEffect(() => {
    get<Sea>("/sea").then(setSea).catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setNote({ text: e.message, bad: true })));
  }, []);
  const sail = async (island: Island) => {
    try {
      setSea(await post<Sea>("/sea/sail", { area: island.id }));
      onSailed();
      go("world"); // ashore at the new island's dock
    } catch (e) {
      if (e instanceof LoggedOut) onLoggedOut();
      else setNote({ text: (e as Error).message, bad: true });
    }
  };
  if (!sea) return <div class="page-pad"><div class="card muted">{note?.text ?? "Unrolling the chart…"}</div></div>;
  return (
    <div class="page-pad sea">
      <div class="row spread">
        <h1 class="display">The sea</h1>
        <span class="muted">Ship tier {sea.ship.tier} of {sea.ship.max_tier} · <KeyButton k="escape" class="small ghost" onClick={() => go("world")}>Back to the island</KeyButton></span>
      </div>
      {note && <div class={`card fade-in ${note.bad ? "error-text" : ""}`}>{note.text}</div>}
      <div class="sea-islands">
        {sea.islands.map((island) => {
          const known = island.reached || island.next;
          return (
            <div class={`sea-island card fade-in ${island.here ? "here" : ""} ${known ? "" : "unknown"}`}>
              <Icon art={known ? island.art : ["ui_lock"]} icon={known ? island.icon : { url: null, text: "❔" }} size={96} />
              <div class="sea-island-text">
                <h3 class="display">{known ? island.name : "Uncharted"}</h3>
                {known && <p class="small muted">{island.description}</p>}
                {island.here && <b class="accent">You are here</b>}
                {!island.here && island.reached && <button class="small primary" onClick={() => sail(island)}>Sail here</button>}
                {island.next && (
                  <>
                    <div class="small">To sail here: {island.needs.length ? island.needs.join(" · ") : "ready!"}</div>
                    <button class="small" onClick={() => sail(island)}>Sail here</button>
                  </>
                )}
                {known && !island.has_map && <div class="small muted">(No map drawn for this island yet.)</div>}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
