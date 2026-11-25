// The motion kit: a few small animations (Web Animations API) every page shares, so the game moves the same way everywhere.
// Each one does nothing when "low effects" is on, so no page has to check.
import { settings } from "../settings";

const calm = () => settings().lowEffects;

/** Something appears: a quick scale-up with a little overshoot. */
export function popIn(el: Element | null, delay = 0): void {
  if (!el || calm()) return;
  el.animate(
    [{ transform: "scale(0.6)", opacity: 0 }, { transform: "scale(1.06)", opacity: 1, offset: 0.7 }, { transform: "scale(1)", opacity: 1 }],
    { duration: 260, delay, easing: "cubic-bezier(0.2, 0.9, 0.3, 1.2)", fill: "backwards" },
  );
}

/** "+12 Iron Ore" rising from a point and fading. `at` is a page position (clientX/Y) or an element to rise from. */
export function floatUp(text: string, at: Element | { x: number; y: number }, opts: { color?: string; big?: boolean } = {}): void {
  const box = at instanceof Element ? at.getBoundingClientRect() : { left: at.x, top: at.y, width: 0, height: 0 };
  const el = document.createElement("div");
  el.className = `float-number${opts.big ? " big" : ""}`;
  el.textContent = text;
  if (opts.color) el.style.color = opts.color;
  el.style.left = `${box.left + box.width / 2}px`;
  el.style.top = `${box.top + box.height / 2}px`;
  document.body.appendChild(el);
  const done = () => el.remove();
  if (calm()) {
    setTimeout(done, 900);
    return;
  }
  el.animate(
    [{ transform: "translate(-50%, -50%) scale(0.8)", opacity: 0 }, { transform: "translate(-50%, -90%) scale(1.1)", opacity: 1, offset: 0.2 },
      { transform: "translate(-50%, -260%) scale(1)", opacity: 0 }],
    { duration: 1100, easing: "ease-out" },
  ).onfinish = done;
}

/** A jolt: a collapse, a wrong key, a hit. */
export function shake(el: Element | null, strength = 6): void {
  if (!el || calm()) return;
  const s = strength;
  el.animate(
    [{ transform: "translate(0)" }, { transform: `translate(${-s}px, 1px)` }, { transform: `translate(${s}px, -1px)` },
      { transform: `translate(${-s * 0.6}px, 0)` }, { transform: `translate(${s * 0.4}px, 0)` }, { transform: "translate(0)" }],
    { duration: 420, easing: "ease-out" },
  );
}

/** A rare item's glow breathing in and out (returns a stop function). `color` defaults to the element's --tier. */
export function glowPulse(el: Element | null, color = "var(--tier, var(--accent))"): () => void {
  if (!el || calm()) return () => {};
  const a = el.animate(
    // a soft breathe, not a flare: the tier colour at partial strength, a small spread
    [{ boxShadow: `0 0 3px 0 color-mix(in srgb, ${color} 35%, transparent)` },
      { boxShadow: `0 0 10px 1px color-mix(in srgb, ${color} 45%, transparent)` },
      { boxShadow: `0 0 3px 0 color-mix(in srgb, ${color} 35%, transparent)` }],
    { duration: 2600, iterations: Infinity, easing: "ease-in-out" },
  );
  return () => a.cancel();
}

/** A page sliding in: from the right when going deeper, from the left when going back. */
export function slideIn(el: Element | null, direction: 1 | -1 = 1): void {
  if (!el || calm()) return;
  el.animate(
    [{ transform: `translateX(${direction * 40}px)`, opacity: 0 }, { transform: "translateX(0)", opacity: 1 }],
    { duration: 240, easing: "cubic-bezier(0.2, 0.8, 0.2, 1)" },
  );
}
