// Big art. Every picture of a thing in the game goes through `Icon`: bundled pixel art first (public/art, offline), then the bot's
// emoji on Discord's CDN, then the plain emoji glyph. Pixel art is scaled crisp (image-rendering: pixelated) at any size.
// Sizes: 48-64 in lists and tiles, 96-128 in detail cards (see SIZE).
import manifest from "../art-manifest.json";
import type { Icon as IconData, Item } from "../types";

const ART = manifest as Record<string, string>;
export const SIZE = { chip: 28, list: 56, tile: 64, card: 128 } as const;

/** The bundled file for the first art name we have, or null. */
export function artUrl(names: string[] | undefined): string | null {
  for (const name of names ?? []) {
    const file = ART[name];
    if (file) return `${import.meta.env.BASE_URL}art/${file}`;
  }
  return null;
}

export function Icon({ art, icon, size = SIZE.list, title, class: cls = "" }: {
  art?: string[]; // bundled art names, best first (the server's item.art; or e.g. ["area_slime_hill"])
  icon?: IconData; // the server's fallback (CDN url or emoji glyph)
  size?: number;
  title?: string;
  class?: string;
}) {
  const local = artUrl(art);
  const src = local ?? icon?.url ?? null;
  const box = { width: `${size}px`, height: `${size}px` };
  if (src) {
    return <img class={`art ${cls}`} src={src} style={box} width={size} height={size} alt={title ?? ""} title={title} draggable={false} />;
  }
  return (
    <span class={`art glyph ${cls}`} style={{ ...box, fontSize: `${Math.round(size * 0.72)}px` }} title={title} role="img">
      {icon?.text ?? "▪️"}
    </span>
  );
}

/** An item's art, with its quality stars (1-3, yellow) in the corner of the art itself, never in its name. */
/** `bare` leaves the stars off the art: the caller shows them with <Stars> (e.g. beside the count). */
export const ItemIcon = ({ item, size, class: cls, bare }: { item: Item; size?: number; class?: string; bare?: boolean }) => {
  const title = item.stars ? `${item.name} (${item.stars}★)` : item.name;
  if (!item.stars || bare) return <Icon art={item.art} icon={item.icon} size={size} title={title} class={cls} />;
  return (
    <span class="item-icon" style={{ "--size": `${size ?? SIZE.list}px` }}>
      <Icon art={item.art} icon={item.icon} size={size} title={title} class={cls} />
      <span class="item-stars" aria-label={`${item.stars} stars`}>{"★".repeat(item.stars)}</span>
    </span>
  );
};

/** Quality stars as the game's own pixel star (ui_star), n in a row. */
export const Stars = ({ n, size = 14 }: { n: number; size?: number }) => (
  <span class="stars" aria-label={`${n} stars`}>{Array.from({ length: n }, () => <Icon art={["ui_star"]} icon={{ url: null, text: "★" }} size={size} />)}</span>
);

/** A small rounded "3 × Iron Ore" chip for hauls and drop lists. */
export function ItemChip({ item, size = SIZE.chip }: { item: Item; size?: number }) {
  return (
    <span class={`chip tier-${item.rarity}${item.rare ? " rare" : ""}`} title={`${item.name} (T${item.rarity})`}>
      <ItemIcon item={item} size={size} />
      {item.quantity !== undefined && <b>{item.quantity.toLocaleString()}</b>}
      <span class="chip-name">{item.name}</span>
    </span>
  );
}
