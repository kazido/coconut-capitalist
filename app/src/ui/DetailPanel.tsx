// The detail panel: a second panel attached to the sidebar's right edge (still an overlay over the game). Items (Bag) and foes
// (Bestiary) share it: a title bar with an X, then whatever the page puts in. It is `position: fixed` so the sidebar's clipping never cuts it.
import type { ComponentChildren } from "preact";
import type { Icon as IconData } from "../types";
import { Icon } from "./Icon";

export function DetailPanel({ title, onClose, art, icon, children }: {
  title: string; onClose: () => void; art?: string[]; icon?: IconData; children: ComponentChildren;
}) {
  return (
    <aside class="detail-panel" aria-label={title}>
      <header class="detail-head">
        <h2 class="display">{title}</h2>
        <button class="small" onClick={onClose} aria-label="Close" title="Close">✕</button>
      </header>
      {(art || icon) && <div class="detail-art"><Icon art={art} icon={icon} size={128} /></div>}
      <div class="detail-body">{children}</div>
    </aside>
  );
}
