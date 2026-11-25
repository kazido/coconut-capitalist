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

/** A character's sheet (app/public/art/chars/<name>.png, scripts/make_tiles.py): 16x18 frames, rows down/left/right/up, columns
 * idle, walk1, walk2, act. */
export const CHAR_W = 16, CHAR_H = 18;
export const CHAR_ROW: Record<string, number> = { "0,1": 0, "-1,0": 1, "1,0": 2, "0,-1": 3 };
const sheets = new Map<string, HTMLImageElement>();
export function charSheet(name: string): HTMLImageElement {
  let img = sheets.get(name);
  if (!img) {
    img = new Image();
    img.src = `${import.meta.env.BASE_URL}art/chars/${name}.png`;
    sheets.set(name, img);
  }
  return img;
}

/** Draw one frame of a character with its feet on the tile at (x, y) (it stands taller than the tile). False if the art isn't there. */
export function drawChar(ctx: CanvasRenderingContext2D, name: string, facing: [number, number], frame: number, x: number, y: number, tile: number): boolean {
  const img = charSheet(name);
  if (!img.complete || !img.naturalWidth) return false;
  const scale = tile / CHAR_W, row = CHAR_ROW[`${facing[0]},${facing[1]}`] ?? 0;
  ctx.drawImage(img, frame * CHAR_W, row * CHAR_H, CHAR_W, CHAR_H, x, y + tile - CHAR_H * scale, tile, CHAR_H * scale);
  return true;
}

/** code -> tile kind, per layer. */
export function byCode(legend: Legend, layer: "ground" | "object"): Map<string, TileKind> {
  return new Map(legend.tiles.filter((t) => t.layer === layer).map((t) => [t.code, t]));
}

/** Draw one tile (its art, or its colour while the art loads or if there is none). */
export function drawTile(ctx: CanvasRenderingContext2D, tile: TileKind | undefined, x: number, y: number, size: number, onLoad?: () => void) {
  if (!tile || tile.id === "none") return;
  const img = tileImage(tile.id, onLoad);
  if (img.complete && img.naturalWidth) {
    // Art taller than a tile (a 16x32 tree) stands on its tile and grows upward.
    const h = (size * img.naturalHeight) / img.naturalWidth;
    ctx.drawImage(img, x, y + size - h, size, h);
  } else {
    ctx.fillStyle = tile.color;
    ctx.fillRect(x, y, size, size);
  }
}
