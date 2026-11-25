// UI layout check: paste into the browser pane's JavaScript tool (or the devtools console) on any app page.
// It lists what a screenshot would show as "looks off", as cheap text: elements whose content spills out of their box, and rows of
// sibling controls that are meant to be equal but are not. Look at a screenshot only when this finds something, or for Phaser scenes
// (canvas: nothing here can see inside it). Check at 1280x800 first (a typical laptop), then the smallest size the page supports.
(() => {
  const root = document.querySelector(".page-over-body") ?? document.body;
  const name = (e) => (e.className && typeof e.className === "string" ? "." + e.className.trim().split(/\s+/).join(".") : e.tagName.toLowerCase());
  const scrolls = (e) => ["auto", "scroll"].includes(getComputedStyle(e).overflowX);
  const spills = [...root.querySelectorAll("*")]
    .filter((e) => e.scrollWidth > e.clientWidth + 1 && !scrolls(e))
    .map((e) => `${name(e)} content ${e.scrollWidth}px > box ${e.clientWidth}px`);
  // sibling buttons/tiles of the same class should be the same size (the UI rule: equal controls)
  const unequal = [];
  for (const parent of root.querySelectorAll("*")) {
    const kids = [...parent.children].filter((k) => k.tagName === "BUTTON");
    const byClass = new Map();
    for (const k of kids) { const c = k.classList[0]; if (c) byClass.set(c, [...(byClass.get(c) ?? []), k]); }
    for (const [c, ks] of byClass) {
      const ws = ks.map((k) => Math.round(k.getBoundingClientRect().width));
      const hs = ks.map((k) => Math.round(k.getBoundingClientRect().height));
      if (ks.length > 1 && (Math.max(...ws) - Math.min(...ws) > 1 || Math.max(...hs) - Math.min(...hs) > 1)) unequal.push(`.${c}: widths ${ws} heights ${hs}`);
    }
  }
  return JSON.stringify({ viewport: `${innerWidth}x${innerHeight}`, spills, unequal }, null, 1);
})();
