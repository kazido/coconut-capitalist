// Coco the tutorial guy's window: you have no tool for a skill (lost or sold it), so Coco sells the starter one for bits.
import { useEffect, useState } from "preact/hooks";
import { get, LoggedOut, post } from "../api";
import { KeyButton, useKeys } from "../ui/keys";

interface Offer { skill: string; name: string; emoji: string | null; price: number; owned: boolean }

/** A small window over the island: the warning, Coco's tool for that skill, and Buy (B) or Not now (Esc). */
export function CocoTools({ skill, onClose, onBought, onLoggedOut }: {
  skill: string; onClose: () => void; onBought: (name: string) => void; onLoggedOut: () => void;
}) {
  const [offer, setOffer] = useState<Offer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    get<Offer>(`/world/coco?skill=${encodeURIComponent(skill)}`)
      .then(setOffer)
      .catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setError((e as Error).message)));
  }, [skill]);
  const buy = () => {
    if (!offer || busy) return;
    setBusy(true);
    post<{ name: string }>("/world/coco/buy", { skill })
      .then((r) => onBought(r.name))
      .catch((e) => {
        if (e instanceof LoggedOut) return onLoggedOut();
        setError((e as Error).message);
        setBusy(false);
      });
  };
  useKeys("Coco's tools", [
    { keys: ["b", "enter"], label: "Buy", run: buy },
    { keys: ["escape", "n"], label: "Not now", run: onClose },
  ], { modal: true });
  return (
    <div class="overlay" onClick={onClose}>
      <div class="card coco-window fade-in" role="dialog" aria-label="Coco's tools" onClick={(e) => e.stopPropagation()}>
        <h2 class="display">Need a tool?</h2>
        <p class="muted">You have no tool for {skill}, so there's nothing to work with. Coco the tutorial guy sells starter ones.</p>
        {offer && (
          <div class="coco-offer">
            <span class="coco-offer-emoji" aria-hidden="true">{offer.emoji}</span>
            <span>{offer.name}</span>
          </div>
        )}
        {error && <p class="error-text">{error}</p>}
        <div class="coco-actions">
          {offer && <KeyButton k="b" class="primary" disabled={busy} onClick={buy}>Buy for {offer.price} bits</KeyButton>}
          <KeyButton k="escape" onClick={onClose}>Not now</KeyButton>
        </div>
      </div>
    </div>
  );
}
