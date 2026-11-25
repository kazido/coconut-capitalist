import { useEffect, useRef } from "preact/hooks";

/**
 * The strike bar: a marker sweeps back and forth; pressing in the gold sweet spot as you dig is a clean strike (less pressure).
 * The numbers come from the server (configs/mining.toml [descent] strike_*). `reading.current()` returns the quality of a press
 * right now: 1 dead centre, falling to 0 at the sweet spot's edge, 0 outside it. The sweet spot moves after every dig (`round`).
 */
export function StrikeBar({ spot: width, seconds, round, reading, flash }: {
  spot: number; // the sweet spot's width, a share of the bar
  seconds: number;
  round: number;
  reading: { current: () => number };
  flash: number | null; // the last strike's quality, shown for a moment
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const centre = useRef(0.5);

  useEffect(() => {
    // A new sweet spot each dig, never hugging the edges.
    const half = width / 2;
    centre.current = half + Math.random() * (1 - 2 * half);
  }, [round, width]);

  useEffect(() => {
    let frame = 0;
    const started = performance.now();
    const position = (now: number) => {
      const t = ((now - started) / 1000 / seconds) % 2; // 0..2: there and back
      return t < 1 ? t : 2 - t;
    };
    reading.current = () => {
      const distance = Math.abs(position(performance.now()) - centre.current);
      return Math.max(0, 1 - distance / (width / 2));
    };
    const draw = (now: number) => {
      const c = canvas.current;
      const ctx = c?.getContext("2d");
      if (c && ctx) {
        const ratio = window.devicePixelRatio || 1;
        const w = c.clientWidth, h = c.clientHeight;
        if (c.width !== w * ratio) { c.width = w * ratio; c.height = h * ratio; }
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
        ctx.clearRect(0, 0, w, h);
        ctx.fillStyle = "#2a2219";
        ctx.beginPath(); ctx.roundRect(0, 0, w, h, 8); ctx.fill();
        const spot = centre.current * w, half = (width / 2) * w;
        const grad = ctx.createLinearGradient(spot - half, 0, spot + half, 0);
        grad.addColorStop(0, "rgba(242,183,5,0)");
        grad.addColorStop(0.5, "rgba(242,183,5,0.95)");
        grad.addColorStop(1, "rgba(242,183,5,0)");
        ctx.fillStyle = grad;
        ctx.fillRect(spot - half, 3, half * 2, h - 6);
        const x = position(now) * w;
        ctx.fillStyle = "#fff6e0";
        ctx.fillRect(x - 2, 0, 4, h);
      }
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [width, seconds]);

  const label = flash === null ? "Press Space in the gold to strike clean" :
    flash >= 0.85 ? "Perfect strike!" : flash > 0 ? "Good strike" : "Missed the sweet spot";
  return (
    <div class="strike">
      <canvas ref={canvas} class="strike-bar" />
      <div class={`strike-label ${flash === null ? "" : flash >= 0.85 ? "perfect" : flash > 0 ? "good" : "miss"}`}>{label}</div>
    </div>
  );
}
