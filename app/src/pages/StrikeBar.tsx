import { useEffect, useRef } from "preact/hooks";

/** How a strike landed, from its quality (1 = dead centre of the gold, 0 = outside it). */
export function landing(quality: number): { word: string; kind: "perfect" | "good" | "miss" } {
  if (quality >= 0.85) return { word: "Perfect!", kind: "perfect" };
  if (quality > 0) return { word: "Good", kind: "good" };
  return { word: "Miss", kind: "miss" };
}

/** Quick-time strikes: only some digs open a window. Inside it the bar zooms in and the marker slows down, and every press
 *  counts as a strike. Outside it, a press is a plain dig (quality 0). Nothing is ever dropped. */
export const QTE_CHANCE = 0.2; // the share of digs that open a window
export const QTE_MS = 1200; // how long the window stays open
export const QTE_SLOW = 2.5; // the marker moves this many times slower inside the window

const FLASH_MS = 450; // how long each press's word stays at the marker
const COLOURS = { perfect: "#f2b705", good: "#5cc56a", miss: "#e2574c" };

/** What the Mine page drives: `press` returns the quality of a press (0 when no window is open), `open` starts a window. */
export interface StrikeControl {
  press: () => number;
  open: () => void;
}

/**
 * The strike bar. It is hidden most of the time. When a window opens, the bar zooms in over a gold sweet spot and a marker
 * sweeps back and forth slowly; each press flashes how it landed (Perfect / Good / Miss) at the marker and the marker keeps
 * going, so rapid presses all count. The numbers come from the server (configs/mining.toml [descent] strike_*); the server
 * decides what a strike is worth (the skill-check rule: the client only reports the quality, 0..1).
 */
export function StrikeBar({ spot: width, seconds, control, paused = false }: {
  spot: number; // the sweet spot's width, a share of the bar
  seconds: number; // one sweep across, outside a window
  control: StrikeControl;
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
    let windowUntil = 0; // the window is open until this clock time (0: none)
    let flash: { at: number; quality: number; until: number } | null = null;
    let frame = 0;

    const position = () => (phase < 1 ? phase : 2 - phase);
    const quality = (x: number) => Math.max(0, 1 - Math.abs(x - centre) / half);

    control.open = () => {
      if (windowUntil > performance.now()) return; // already open: let it play out
      windowUntil = performance.now() + QTE_MS;
      centre = newSpot();
    };

    control.press = () => {
      // (by the clock, not the frame loop: a hidden window draws no frames)
      if (windowUntil <= performance.now() || pausedRef.current) return 0;
      const x = position();
      const q = quality(x);
      flash = { at: x, quality: q, until: performance.now() + FLASH_MS };
      return q;
    };

    const draw = (now: number) => {
      const dt = (now - last) / 1000;
      last = now;
      const open = windowUntil > now;
      if (!pausedRef.current) phase = (phase + dt / (seconds * (open ? QTE_SLOW : 1))) % 2;

      const c = canvas.current;
      c?.classList.toggle("open", open);
      const ctx = c?.getContext("2d");
      if (c && ctx && open) {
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
        // the call to action, top left
        ctx.font = `700 15px ${getComputedStyle(c).getPropertyValue("--font-display") || "sans-serif"}`;
        ctx.fillStyle = "#fff6e0";
        ctx.fillText("STRIKE!", 2, 16);
        // the marker, and the word for the last press while it shows
        const x = position() * w;
        if (flash && now < flash.until) {
          const kind = landing(flash.quality).kind;
          const left = (flash.until - now) / FLASH_MS;
          const fx = flash.at * w;
          ctx.fillStyle = COLOURS[kind];
          ctx.globalAlpha = 0.25 + 0.35 * left;
          ctx.fillRect(fx - 9, barTop, 18, barH);
          ctx.globalAlpha = 1;
          const word = landing(flash.quality).word;
          const tw = ctx.measureText(word).width;
          ctx.fillText(word, Math.min(w - tw - 2, Math.max(2, fx - tw / 2)), 16);
        }
        ctx.fillStyle = "#fff6e0";
        ctx.fillRect(x - 2, barTop, 4, barH);
      }
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [width, seconds]);

  return <canvas ref={canvas} class="strike-bar" aria-label="Quick strike: press Space while the marker is in the gold" />;
}
