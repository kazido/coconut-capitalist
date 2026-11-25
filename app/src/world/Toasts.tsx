// Item toasts for the world view: "+3 Copper" at the bottom-left, up to 4 stacked. A repeat of the same item merges into
// the one toast (+3 becomes +5) and restarts its fade. Notices and errors use the same stack in another colour.
import { useEffect, useRef, useState } from "preact/hooks";
import { Icon } from "../ui/Icon";

const MAX = 4;
const LIFE_MS = 3000;

interface Toast { key: string; text: string; id?: string; qty?: number; name?: string; kind: "item" | "info" | "rare" | "bad" }

export interface Toaster {
  /** An item gained: merges with a live toast of the same item. */
  gain: (id: string, name: string, qty: number) => void;
  /** A plain line: a notice ("info"), a find worth a cheer ("rare") or an error ("bad"). */
  say: (text: string, kind?: "info" | "rare" | "bad") => void;
  toasts: Toast[];
}

export function useToasts(): Toaster {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const timers = useRef(new Map<string, number>());
  const seq = useRef(0);
  useEffect(() => () => timers.current.forEach((t) => clearTimeout(t)), []);

  const arm = (key: string) => {
    clearTimeout(timers.current.get(key));
    timers.current.set(key, window.setTimeout(() => {
      timers.current.delete(key);
      setToasts((l) => l.filter((t) => t.key !== key));
    }, LIFE_MS));
  };
  const push = (match: string | null, make: (old?: Toast) => Toast) => {
    setToasts((l) => {
      const old = match ? l.find((t) => t.key === match) : undefined;
      const next = make(old);
      arm(next.key);
      const rest = l.filter((t) => t.key !== next.key);
      const out = [...rest, next].slice(-MAX); // newest last, so the stack grows upward
      for (const t of l) if (!out.includes(t) && t.key !== next.key) { clearTimeout(timers.current.get(t.key)); timers.current.delete(t.key); }
      return out;
    });
  };
  return {
    toasts,
    gain: (id, name, qty) => push(`item:${id}`, (old) => {
      const q = (old?.qty ?? 0) + qty;
      return { key: `item:${id}`, id, name, qty: q, text: `+${q} ${name}`, kind: "item" };
    }),
    say: (text, kind = "info") => push(null, () => ({ key: `say:${++seq.current}`, text, kind })),
  };
}

export function Toasts({ toasts }: { toasts: Toast[] }) {
  if (!toasts.length) return null;
  return (
    <div class="world-toasts" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.key + (t.qty ?? "")} class={`world-toast ${t.kind}`}>
          {t.id && <Icon art={[t.id]} size={24} />}
          <span>{t.text}</span>
        </div>
      ))}
    </div>
  );
}
