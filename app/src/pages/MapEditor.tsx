// The Map Editor (dev only): paint the hand-made world maps (configs/maps/<id>.json). Pick a tile from the palette (it knows its
// layer: ground or object), then click or drag on the map. Tools: brush, fill, eyedropper, spawn, person. Save writes the file
// through the dev server (cococap/api/dev.py checks it against the legend first), and the server reloads on the edit.
import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import { get, post } from "../api";
import { KeyButton, useKeys } from "../ui/keys";
import { byCode, drawTile, type HandMap, type Legend, loadLegend, type TileKind, tileUrl } from "../world/tiles";

type Tool = "brush" | "fill" | "pick" | "spawn" | "npc";
const TOOLS: { id: Tool; key: string; label: string }[] = [
  { id: "brush", key: "b", label: "Brush" },
  { id: "fill", key: "f", label: "Fill" },
  { id: "pick", key: "i", label: "Pick" },
  { id: "spawn", key: "p", label: "Spawn" },
  { id: "npc", key: "n", label: "Person" },
];
const UNDO_LIMIT = 100;

interface MapList {
  maps: { id: string; area: string; name: string }[];
  areas: { id: string; name: string }[];
}

const blank = (id: string, area: string, w: number, h: number): HandMap => ({
  id, area, name: "", width: w, height: h, ground: Array(h).fill(".".repeat(w)), objects: Array(h).fill(".".repeat(w)),
  spawn: [Math.floor(w / 2), Math.floor(h / 2)], npcs: {},
});

function setChar(row: string, x: number, c: string): string {
  return row.slice(0, x) + c + row.slice(x + 1);
}

export function MapEditor() {
  const [legend, setLegend] = useState<Legend | null>(null);
  const [list, setList] = useState<MapList | null>(null);
  const [map, setMap] = useState<HandMap | null>(null);
  const [tile, setTile] = useState<TileKind | null>(null);
  const [tool, setTool] = useState<Tool>("brush");
  const [npcId, setNpcId] = useState("");
  const [cell, setCell] = useState(24);
  const [grid, setGrid] = useState(true);
  const [hover, setHover] = useState<[number, number] | null>(null);
  const [note, setNote] = useState<{ text: string; bad?: boolean } | null>(null);
  const [dirty, setDirty] = useState(false);
  const [, redraw] = useState(0);
  const undo = useRef<HandMap[]>([]);
  const painting = useRef(false);
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    loadLegend().then((l) => {
      setLegend(l);
      setTile(l.tiles.find((t) => t.id === "grass") ?? l.tiles[0]);
      setNpcId(l.npcs[0]?.id ?? "");
    }).catch((e) => setNote({ text: e.message, bad: true }));
    get<MapList>("/dev/maps").then((ls) => {
      setList(ls);
      if (ls.maps[0]) open(ls.maps[0].id);
    }).catch((e) => setNote({ text: e.message, bad: true }));
  }, []);

  const open = (id: string) => get<HandMap>(`/world/maps/${id}`).then((m) => { setMap(m); undo.current = []; setDirty(false); })
    .catch((e) => setNote({ text: e.message, bad: true }));

  const ground = useMemo(() => (legend ? byCode(legend, "ground") : new Map<string, TileKind>()), [legend]);
  const objects = useMemo(() => (legend ? byCode(legend, "object") : new Map<string, TileKind>()), [legend]);

  /** Change the map, keeping an undo step (one per stroke: `snapshot` is false while dragging). */
  const change = (next: HandMap, snapshot = true) => {
    if (snapshot && map) undo.current = [...undo.current.slice(-UNDO_LIMIT + 1), map];
    setMap(next);
    setDirty(true);
  };

  const layerOf = (t: TileKind) => (t.layer === "ground" ? "ground" : "objects") as "ground" | "objects";

  const paintAt = (x: number, y: number, snapshot: boolean) => {
    if (!map || !tile || x < 0 || y < 0 || x >= map.width || y >= map.height) return;
    const key = `${x},${y}`;
    if (tool === "pick") {
      const o = objects.get(map.objects[y][x]);
      setTile(o && o.id !== "none" ? o : ground.get(map.ground[y][x]) ?? tile);
      setTool("brush");
      return;
    }
    if (tool === "spawn") return change({ ...map, spawn: [x, y] }, snapshot);
    if (tool === "npc") {
      if (!npcId) return;
      const person = legend!.tiles.find((t) => t.opens === "npc")!;
      return change({ ...map, objects: map.objects.map((r, i) => (i === y ? setChar(r, x, person.code) : r)), npcs: { ...map.npcs, [key]: npcId } }, snapshot);
    }
    const layer = layerOf(tile);
    if (tool === "fill") {
      const rows = map[layer].map((r) => r.split(""));
      const from = rows[y][x];
      if (from === tile.code) return;
      const stack: [number, number][] = [[x, y]];
      while (stack.length) {
        const [cx, cy] = stack.pop()!;
        if (cx < 0 || cy < 0 || cx >= map.width || cy >= map.height || rows[cy][cx] !== from) continue;
        rows[cy][cx] = tile.code;
        stack.push([cx + 1, cy], [cx - 1, cy], [cx, cy + 1], [cx, cy - 1]);
      }
      return change({ ...map, [layer]: rows.map((r) => r.join("")) }, snapshot);
    }
    if (map[layer][y][x] === tile.code) return;
    const npcs = { ...map.npcs };
    if (layer === "objects") delete npcs[key]; // painting over a person removes them
    change({ ...map, [layer]: map[layer].map((r, i) => (i === y ? setChar(r, x, tile.code) : r)), npcs }, snapshot);
  };

  const cellAt = (e: MouseEvent): [number, number] => {
    const r = canvas.current!.getBoundingClientRect();
    return [Math.floor((e.clientX - r.left) / cell), Math.floor((e.clientY - r.top) / cell)];
  };

  const resize = (w: number, h: number) => {
    if (!map || w < 4 || h < 4 || w > 200 || h > 200) return;
    const fit = (rows: string[], fill: string) =>
      Array.from({ length: h }, (_, y) => (rows[y] ?? "").slice(0, w).padEnd(w, fill));
    const npcs = Object.fromEntries(Object.entries(map.npcs).filter(([k]) => { const [x, y] = k.split(",").map(Number); return x < w && y < h; }));
    change({ ...map, width: w, height: h, ground: fit(map.ground, "."), objects: fit(map.objects, "."), npcs,
      spawn: [Math.min(map.spawn[0], w - 1), Math.min(map.spawn[1], h - 1)] });
  };

  const save = async () => {
    if (!map) return;
    try {
      const { id, ...body } = map;
      await post(`/dev/maps/${id}`, body);
      setDirty(false);
      setNote({ text: `Saved ${id}. The server reloads in a second.` });
      get<MapList>("/dev/maps").then(setList).catch(() => {});
    } catch (e) {
      setNote({ text: (e as Error).message, bad: true });
    }
  };

  const newMap = () => {
    const id = prompt("New map id (lower-case, e.g. twilight_desert_hub):")?.trim();
    if (!id || !list) return;
    setMap(blank(id, list.areas[0]?.id ?? "", 32, 24));
    undo.current = [];
    setDirty(true);
  };

  const stepUndo = () => {
    const prev = undo.current.pop();
    if (prev) { setMap(prev); setDirty(true); }
  };

  useKeys("Map Editor", [
    ...TOOLS.map((t) => ({ keys: [t.key], label: t.label, run: () => setTool(t.id) })),
    { keys: ["z"], label: "Undo", run: stepUndo, repeat: true },
    { keys: ["g"], label: "Grid lines", run: () => setGrid((g) => !g) },
    { keys: ["-"], label: "Zoom out", run: () => setCell((c) => Math.max(8, c - 4)) },
    { keys: ["="], label: "Zoom in", run: () => setCell((c) => Math.min(48, c + 4)) },
    { keys: ["enter"], label: "Save", run: save },
  ]);

  // draw
  useEffect(() => {
    const cv = canvas.current;
    if (!cv || !map || !legend) return;
    cv.width = map.width * cell;
    cv.height = map.height * cell;
    const ctx = cv.getContext("2d")!;
    ctx.imageSmoothingEnabled = false;
    const again = () => redraw((n) => n + 1);
    for (let y = 0; y < map.height; y++) {
      for (let x = 0; x < map.width; x++) {
        drawTile(ctx, ground.get(map.ground[y][x]), x * cell, y * cell, cell, again);
        drawTile(ctx, objects.get(map.objects[y][x]), x * cell, y * cell, cell, again);
      }
    }
    if (grid) {
      ctx.strokeStyle = "rgba(0,0,0,0.18)";
      ctx.lineWidth = 1;
      for (let x = 0; x <= map.width; x++) { ctx.beginPath(); ctx.moveTo(x * cell + 0.5, 0); ctx.lineTo(x * cell + 0.5, cv.height); ctx.stroke(); }
      for (let y = 0; y <= map.height; y++) { ctx.beginPath(); ctx.moveTo(0, y * cell + 0.5); ctx.lineTo(cv.width, y * cell + 0.5); ctx.stroke(); }
    }
    ctx.font = `bold ${Math.max(9, cell / 2.4)}px sans-serif`;
    ctx.textAlign = "center";
    for (const [k, id] of Object.entries(map.npcs)) {
      const [x, y] = k.split(",").map(Number);
      const name = legend.npcs.find((n) => n.id === id)?.name ?? id;
      ctx.fillStyle = "rgba(0,0,0,0.65)";
      ctx.fillRect(x * cell - cell / 2, y * cell - cell / 2.4, cell * 2, cell / 2.4);
      ctx.fillStyle = "#fff";
      ctx.fillText(name.split(" ")[0], x * cell + cell / 2, y * cell - 3);
    }
    const [sx, sy] = map.spawn;
    ctx.strokeStyle = "#f2b705";
    ctx.lineWidth = 3;
    ctx.strokeRect(sx * cell + 2, sy * cell + 2, cell - 4, cell - 4);
    if (hover) {
      ctx.strokeStyle = "#fff";
      ctx.lineWidth = 2;
      ctx.strokeRect(hover[0] * cell + 1, hover[1] * cell + 1, cell - 2, cell - 2);
    }
  });

  if (!legend || !list) return <div class="page-pad"><div class="card muted">{note?.text ?? "Loading the editor…"}</div></div>;

  const palette = (layer: "ground" | "object") => legend.tiles.filter((t) => t.layer === layer && t.opens !== "npc");
  const hoverInfo = hover && map && hover[0] < map.width && hover[1] < map.height
    ? `${hover[0]},${hover[1]}  ${ground.get(map.ground[hover[1]][hover[0]])?.name ?? "?"} / ${objects.get(map.objects[hover[1]][hover[0]])?.name ?? "?"}` : "";

  return (
    <div class="page-pad map-editor">
      <div class="row spread">
        <h1 class="display">Map Editor</h1>
        {note && <span class={note.bad ? "error-text" : "muted"}>{note.text}</span>}
      </div>
      <div class="row">
        <select value={map?.id ?? ""} onChange={(e) => {
          const id = (e.target as HTMLSelectElement).value;
          if (!dirty || confirm("Drop the unsaved changes?")) open(id);
        }}>
          {map && !list.maps.some((m) => m.id === map.id) && <option value={map.id}>{map.id} (new)</option>}
          {list.maps.map((m) => <option value={m.id}>{m.id}</option>)}
        </select>
        <button class="small" onClick={newMap}>New map</button>
        {map && <>
          <label class="small">Area <select value={map.area} onChange={(e) => change({ ...map, area: (e.target as HTMLSelectElement).value })}>
            {list.areas.map((a) => <option value={a.id}>{a.name}</option>)}
          </select></label>
          <label class="small">Name <input value={map.name} size={14} onInput={(e) => change({ ...map, name: (e.target as HTMLInputElement).value })} /></label>
          <label class="small">W <input type="number" value={map.width} style="width:4em" onChange={(e) => resize(+(e.target as HTMLInputElement).value, map.height)} /></label>
          <label class="small">H <input type="number" value={map.height} style="width:4em" onChange={(e) => resize(map.width, +(e.target as HTMLInputElement).value)} /></label>
          <KeyButton k="enter" class={`small ${dirty ? "primary" : ""}`} onClick={save}>Save{dirty ? " *" : ""}</KeyButton>
        </>}
      </div>
      <div class="map-editor-body">
        <aside class="card map-editor-side">
          <h3>Tools</h3>
          <div class="row">
            {TOOLS.map((t) => (
              <KeyButton k={t.key} class={`small ${tool === t.id ? "active-choice" : ""}`} onClick={() => setTool(t.id)}>{t.label}</KeyButton>
            ))}
            <KeyButton k="z" class="small" onClick={stepUndo}>Undo</KeyButton>
          </div>
          {tool === "npc" && (
            <select value={npcId} onChange={(e) => setNpcId((e.target as HTMLSelectElement).value)}>
              {legend.npcs.map((n) => <option value={n.id}>{n.name}</option>)}
            </select>
          )}
          {(["ground", "object"] as const).map((layer) => (
            <>
              <h3>{layer === "ground" ? "Ground" : "Objects"}</h3>
              <div class="map-palette">
                {palette(layer).map((t) => (
                  <button title={`${t.name} (${t.code})${t.skill ? ` · ${t.skill}` : ""}${t.opens ? ` · opens ${t.opens}` : ""}`}
                    class={`map-swatch ${tile?.id === t.id ? "on" : ""}`}
                    onClick={() => { setTile(t); if (tool !== "fill") setTool("brush"); }}>
                    {t.id === "none" ? <span class="muted small">erase</span> : <img src={tileUrl(t.id)} alt="" style={{ background: t.color }} />}
                  </button>
                ))}
              </div>
            </>
          ))}
          <p class="muted small">{tile ? `${tile.name} (${tile.layer})` : ""}<br />{hoverInfo}</p>
          <p class="muted small">Drag to paint. Spawn: the yellow box. Person: places one on the map (painting over it removes it).
            <Kbd>-</Kbd>/<Kbd>=</Kbd> zoom, <Kbd>G</Kbd> grid.</p>
        </aside>
        <div class="map-editor-canvas">
          {map && (
            <canvas ref={canvas}
              onMouseDown={(e) => { painting.current = true; if (map) undo.current = [...undo.current.slice(-UNDO_LIMIT + 1), map]; paintAt(...cellAt(e), false); }}
              onMouseMove={(e) => { const c = cellAt(e); setHover(c); if (painting.current && tool === "brush") paintAt(...c, false); }}
              onMouseUp={() => { painting.current = false; }}
              onMouseLeave={() => { painting.current = false; setHover(null); }} />
          )}
        </div>
      </div>
    </div>
  );
}

const Kbd = ({ children }: { children: string }) => <span class="key">{children}</span>;
