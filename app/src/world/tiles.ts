// The world grid's shared client pieces: the tile legend and hand-made map types (cococap/api/world.py) and the tile art
// (app/public/art/tiles/<id>.png, drawn by scripts/make_tiles.py). Used by the World page and the Map Editor.
import { get } from "../api";

export interface TileKind {
  id: string;
  name: string;
  layer: "ground" | "object";
  code: string;
  walk: boolean;
  fish: boolean;
  skill: string | null;
  size: number;
  respawn: number;
  rare: number;
  opens: string;
  color: string;
}

export interface Legend {
  tiles: TileKind[];
  npcs: { id: string; name: string }[];
}

export interface HandMap {
  id: string;
  area: string;
  name: string;
  width: number;
  height: number;
  ground: string[];
  objects: string[];
  spawn: [number, number];
  npcs: Record<string, string>; // "x,y" -> npc id
}

export const tileUrl = (id: string) => `${import.meta.env.BASE_URL}art/tiles/${id}.png`;

let legendCache: Promise<Legend> | null = null;
export const loadLegend = (): Promise<Legend> => (legendCache ??= get<Legend>("/world/legend").catch((e) => { legendCache = null; throw e; }));

/** Every tile's image, loaded once (a missing png just draws the tile's colour). */
const images = new Map<string, HTMLImageElement>();
export function tileImage(id: string, onLoad?: () => void): HTMLImageElement {
  let img = images.get(id);
  if (!img) {
    img = new Image();
    img.src = tileUrl(id);
    images.set(id, img);
  }
  if (onLoad && !img.complete) img.addEventListener("load", onLoad, { once: true });
  return img;
}

/** code -> tile kind, per layer. */
export function byCode(legend: Legend, layer: "ground" | "object"): Map<string, TileKind> {
  return new Map(legend.tiles.filter((t) => t.layer === layer).map((t) => [t.code, t]));
}

/** Draw one tile (its art, or its colour while the art loads or if there is none). */
export function drawTile(ctx: CanvasRenderingContext2D, tile: TileKind | undefined, x: number, y: number, size: number, onLoad?: () => void) {
  if (!tile || tile.id === "none") return;
  const img = tileImage(tile.id, onLoad);
  if (img.complete && img.naturalWidth) ctx.drawImage(img, x, y, size, size);
  else {
    ctx.fillStyle = tile.color;
    ctx.fillRect(x, y, size, size);
  }
}
