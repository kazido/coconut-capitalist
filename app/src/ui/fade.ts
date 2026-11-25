// Things that fade out before they go (a card, a banner, a note): the fade-in / fade-out classes are in styles.css.
import { useEffect, useState } from "preact/hooks";

export const FADE_MS = 180;

/** Keep a value on screen a moment after it goes, so it can fade out: [what to show, whether it is leaving]. */
export function useFade<T>(value: T | null | ""): [T | null, boolean] {
  const [shown, setShown] = useState<T | null>(value || null);
  const [leaving, setLeaving] = useState(false);
  useEffect(() => {
    if (value) { setShown(value); setLeaving(false); return; }
    if (!shown) return;
    setLeaving(true);
    const t = setTimeout(() => { setShown(null); setLeaving(false); }, FADE_MS);
    return () => clearTimeout(t);
  }, [value]);
  return [value || shown, leaving && !value];
}
