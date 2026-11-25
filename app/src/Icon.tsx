import type { Icon as IconData, Item } from "./types";

export function Icon({ icon, size = 24, fallback = "▪️" }: { icon: IconData; size?: number; fallback?: string }) {
  if (icon.url) return <img class="icon" src={icon.url} width={size} height={size} alt="" loading="lazy" />;
  return <span class="icon glyph" style={{ fontSize: `${Math.round(size * 0.8)}px` }}>{icon.text ?? fallback}</span>;
}

export function ItemChip({ item, size = 22 }: { item: Item; size?: number }) {
  return (
    <span class={`chip rarity-${item.rarity}${item.rare ? " rare" : ""}`} title={item.name}>
      <Icon icon={item.icon} size={size} />
      {item.quantity !== undefined && <b>{item.quantity.toLocaleString()}</b>}
      <span class="chip-name">{item.name}</span>
    </span>
  );
}
