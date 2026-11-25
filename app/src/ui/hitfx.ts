// Pixel sparks for a rock strike: square chips that fly out in 4 steps (stepped, no glow, no fade blur). Callers skip it on Low effects.
import { settings } from "../settings";

/** `at`: the element (or screen point) the chips fly from. `big` for a crit. */
export function sparks(at: Element | { x: number; y: number }, n: number, big = false): void {
  if (settings().lowEffects) return;
  const box = at instanceof Element ? at.getBoundingClientRect() : { left: at.x, top: at.y, width: 0, height: 0 };
  const cx = box.left + box.width / 2, cy = box.top + box.height / 2;
  for (let i = 0; i < n; i++) {
    const chip = document.createElement("div");
    chip.style.cssText = `position:fixed;z-index:60;pointer-events:none;width:6px;height:6px;background:${big ? "var(--c8)" : "var(--c7)"};left:${cx}px;top:${cy}px`;
    document.body.appendChild(chip);
    const a = Math.random() * Math.PI * 2, r = 24 + Math.random() * 36;
    chip.animate([{ transform: "translate(0,0)", opacity: 1 }, { transform: `translate(${Math.round(Math.cos(a) * r)}px,${Math.round(Math.sin(a) * r)}px)`, opacity: 0 }],
      { duration: 400, easing: "steps(4, end)" }).onfinish = () => chip.remove();
  }
}
