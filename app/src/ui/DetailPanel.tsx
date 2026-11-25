// The detail panel: a second panel attached to the sidebar's right edge (still an overlay over the game). Items (Bag) and foes
// (Bestiary) share it. It is always open while the sidebar is (it closes with it): a title bar, then whatever the page puts in. It is absolute against the sidebar itself (its containing block is outside the clipped content), so both animate as one.
import type { ComponentChildren } from "preact";
import type { Icon as IconData } from "../types";
import { Icon } from "./Icon";

export function DetailPanel({ title, art, icon, children }: {
  title: string; art?: string[]; icon?: IconData; children: ComponentChildren;
}) {
  return (
    <aside class="detail-panel" aria-label={title}>
      <header class="detail-head">
        <h2 class="display">{title}</h2>
      </header>
      {(art || icon) && <div class="detail-art"><Icon art={art} icon={icon} size={128} /></div>}
      <div class="detail-body">{children}</div>
    </aside>
  );
}
