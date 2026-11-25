// Coco the tutorial guy's window: the starter tools she sells, one row per skill. Opened by a refused chop or cast (`focus` is the
// skill you have no tool for) or by talking to Coco (`focus` is null). Keys 1-4 buy the row shown, Esc closes.
import { useEffect, useState } from "preact/hooks";
import { get, LoggedOut, post } from "../api";
import { KeyButton, useKeys } from "../ui/keys";

interface Offer { skill: string; name: string; emoji: string | null; price: number; owned: boolean }

export function CocoTools({ focus, onClose, onBought, onLoggedOut }: {
  focus: string | null; onClose: () => void; onBought: (name: string) => void; onLoggedOut: () => void;
}) {
  const [offers, setOffers] = useState<Offer[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = () => get<{ offers: Offer[] }>("/world/coco")
    .then((r) => setOffers(r.offers))
    .catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setError((e as Error).message)));
  useEffect(() => { load(); }, []);
  const buy = (o: Offer) => {
    if (busy || o.owned) return;
    setBusy(true);
    setError(null);
    post<{ name: string }>("/world/coco/buy", { skill: o.skill })
      .then((r) => { onBought(r.name); return load(); })
      .catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setError((e as Error).message)))
      .finally(() => setBusy(false));
  };
  useKeys("Coco's tools", [
    ...(offers ?? []).slice(0, 4).map((o, i) => ({ keys: [String(i + 1)], label: `Buy ${o.name}`, run: () => buy(o) })),
    { keys: ["escape", "n"], label: "Close", run: onClose },
  ], { modal: true });
  const focusName = focus && offers?.find((o) => o.skill === focus)?.name;
  return (
    <div class="overlay" onClick={onClose}>
      <div class="card coco-window fade-in" role="dialog" aria-label="Coco's tools" onClick={(e) => e.stopPropagation()}>
        <h2 class="display">{focus ? "Need a tool?" : "Coco's tools"}</h2>
        <p class="muted">
          {focus ? `You have no ${focus} tool, so there's nothing to work with yet. ${focusName ?? "A starter tool"} is here.` : "Lost or sold your tools? I sell the starter ones, one per skill."}
        </p>
        {offers && (
          <ul class="coco-offers">
            {offers.map((o, i) => (
              <li key={o.skill} class={`coco-offer ${focus === o.skill ? "focus" : ""}`}>
                <span class="coco-offer-emoji" aria-hidden="true">{o.emoji}</span>
                <span class="coco-offer-name">{o.name}</span>
                {o.owned
                  ? <span class="muted">You have one</span>
                  : <KeyButton k={String(i + 1)} class="small" disabled={busy} onClick={() => buy(o)}>{o.price} bits</KeyButton>}
              </li>
            ))}
          </ul>
        )}
        {error && <p class="error-text">{error}</p>}
        <KeyButton k="escape" onClick={onClose}>Close</KeyButton>
      </div>
    </div>
  );
}
