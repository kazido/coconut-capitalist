import { useEffect, useRef } from "preact/hooks";

/** How a strike landed, from its quality (1 = dead centre of the gold, 0 = outside it). */
export function landing(quality: number): { word: string; kind: "perfect" | "good" | "miss" } {
  if (quality >= 0.85) return { word: "Perfect!", kind: "perfect" };
  if (quality > 0) return { word: "Good", kind: "good" };
  return { word: "Miss", kind: "miss" };
}

const FREEZE_MS = 600; // how long the marker stays where you struck, showing how it landed
const COLOURS = { perfect: "#f2b705", good: "#5cc56a", miss: "#e2574c" };

/**
 * The strike bar: a marker sweeps back and forth over a gold sweet spot. When you strike, the marker FREEZES where you pressed for
 * a moment and says how it landed (Perfect / Good / Miss) right there; then a new sweet spot appears and the marker moves on.
 * The numbers come from the server (configs/mining.toml [descent] strike_*); the server decides what a strike is worth
 * (the skill-check rule: the client only reports the quality, 0..1).
 *
 * `control.press()` returns the quality of a strike right now, or null while the marker is still frozen from the last one.
 */
export function StrikeBar({ spot: width, seconds, control, paused = false }: {
  spot: number; // the sweet spot's width, a share of the bar
  seconds: number; // one sweep across
  control: { press: () => number | null };
  paused?: boolean;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const pausedRef = useRef(paused);
  pausedRef.current = paused;

  useEffect(() => {
    const half = width / 2;
    const newSpot = () => half + Math.random() * (1 - 2 * half); // never hugging the edges
    let centre = newSpot();
    let phase = 0; // 0..2: there (0..1) and back (1..2)
    let last = performance.now();
    let frozen: { at: number; quality: number; until: number } | null = null;
    let frame = 0;

    const position = () => (phase < 1 ? phase : 2 - phase);
    const quality = (x: number) => Math.max(0, 1 - Math.abs(x - centre) / half);

    const thaw = (now: number) => {
      if (frozen && now >= frozen.until) {
        frozen = null;
        centre = newSpot(); // the next strike gets a new sweet spot
      }
    };

    control.press = () => {
      thaw(performance.now()); // (by the clock, not the frame loop: a hidden window draws no frames)
      if (frozen || pausedRef.current) return null;
      const x = position();
      const q = quality(x);
      frozen = { at: x, quality: q, until: performance.now() + FREEZE_MS };
      return q;
    };

    const draw = (now: number) => {
      const dt = (now - last) / 1000;
      last = now;
      thaw(now);
      if (!frozen && !pausedRef.current) phase = (phase + dt / seconds) % 2;

      const c = canvas.current;
      const ctx = c?.getContext("2d");
      if (c && ctx) {
        const ratio = window.devicePixelRatio || 1;
        const w = c.clientWidth, h = c.clientHeight;
        if (c.width !== Math.round(w * ratio)) { c.width = Math.round(w * ratio); c.height = Math.round(h * ratio); }
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
        ctx.clearRect(0, 0, w, h);
        const barTop = 22, barH = h - barTop;
        ctx.fillStyle = "#1c150f";
        ctx.beginPath(); ctx.roundRect(0, barTop, w, barH, 8); ctx.fill();
        // the sweet spot: brightest in the middle (a perfect strike), fading to its edges
        const spot = centre * w, spotHalf = half * w;
        const grad = ctx.createLinearGradient(spot - spotHalf, 0, spot + spotHalf, 0);
        grad.addColorStop(0, "rgba(242,183,5,0)");
        grad.addColorStop(0.35, "rgba(242,183,5,0.75)");
        grad.addColorStop(0.5, "rgba(255,226,120,1)");
        grad.addColorStop(0.65, "rgba(242,183,5,0.75)");
        grad.addColorStop(1, "rgba(242,183,5,0)");
        ctx.fillStyle = grad;
        ctx.fillRect(spot - spotHalf, barTop + 3, spotHalf * 2, barH - 6);
        // the marker
        const x = (frozen ? frozen.at : position()) * w;
        if (frozen) {
          const kind = landing(frozen.quality).kind;
          const left = Math.max(0, (frozen.until - now) / FREEZE_MS);
          ctx.fillStyle = COLOURS[kind];
          ctx.globalAlpha = 0.25 + 0.35 * left;
          ctx.fillRect(x - 9, barTop, 18, barH);
          ctx.globalAlpha = 1;
          ctx.fillRect(x - 3, barTop - 2, 6, barH + 4);
          // the word, above the marker, kept inside the bar's ends
          ctx.font = `700 15px ${getComputedStyle(c).getPropertyValue("--font-display") || "sans-serif"}`;
          const word = landing(frozen.quality).word;
          const tw = ctx.measureText(word).width;
          const tx = Math.min(w - tw - 2, Math.max(2, x - tw / 2));
          ctx.fillText(word, tx, 16);
        } else {
          ctx.fillStyle = "#fff6e0";
          ctx.fillRect(x - 2, barTop, 4, barH);
        }
      }
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [width, seconds]);

  return <canvas ref={canvas} class="strike-bar" aria-label="Strike bar: press Space when the marker is in the gold" />;
}
