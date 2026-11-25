// The type sheet: every font pairing set on real game text, side by side, so the owner can pick one. "Use this" makes it the
// game's font (the `fonts` setting); the default is theme/fonts.ts DEFAULT_PAIRING.
import { usePaged } from "../Sidebar";
import { updateSettings, useSettings } from "../settings";
import { PAIRINGS, type Pairing } from "../theme/fonts";
import { Icon } from "../ui/Icon";

export function TypeSheet() {
  const s = useSettings();
  const paged = usePaged(PAIRINGS, 1); // one pairing a page: the pager at the top of the sidebar steps through them
  const i = paged.page;
  return (
    <div class="type-sheet">
      <Sample p={PAIRINGS[i]} chosen={s.fonts === PAIRINGS[i].id} />
    </div>
  );
}

function Sample({ p, chosen }: { p: Pairing; chosen: boolean }) {
  const display = { fontFamily: p.display, fontWeight: p.displayWeight };
  const body = { fontFamily: p.body };
  return (
    <section class={`card type-card ${chosen ? "chosen" : ""}`} style={body}>
      <div class="row spread">
        <span class="eyebrow">{p.name}</span>
        {chosen ? <span class="pill good">In use</span> :
          <button class="primary small" style={display} onClick={() => updateSettings({ fonts: p.id })}>Use this</button>}
      </div>
      <h2 style={{ ...display, fontSize: "2rem", margin: "6px 0 2px", lineHeight: 1.05 }}>Slime Hill</h2>
      <div class="muted small">{p.feel}</div>
      <div class="type-demo">
        <div class="type-item tier-5">
          <Icon art={["fish_tuna"]} size={64} />
          <div>
            <div style={{ ...display, fontSize: "1.35rem" }}>Tuna <span class="tier-tag">T5</span></div>
            <div class="small">A big, fast fish of the open reef. Fights hard and sells for a lot.</div>
          </div>
        </div>
        <div class="type-numbers">
          <span style={{ ...display, fontSize: "2rem", color: "var(--accent)" }}>+1,250</span>
          <span class="muted small">bits</span>
          <span style={{ ...display, fontSize: "1.5rem", color: "var(--good)", marginLeft: "auto" }}>Perfect!</span>
        </div>
        <p class="small" style={{ margin: 0 }}>Dig row by row. Leave before it caves in. 0123456789</p>
        <div class="row">
          <button class="primary" style={display}>Start mining</button>
          <button style={display}>Inventory</button>
        </div>
      </div>
    </section>
  );
}
