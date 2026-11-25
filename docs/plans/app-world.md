Status: BUILDING again (2026-11-25): the walkable island is home (the painted scene felt crowded). Movement is RuneScape-like (below).
and "the world is home". Next: the list at the bottom.

## Decisions since the plan (owner, 2026-11-25)
- **The world is home.** The walkable island IS the game screen. Inventory, the sea map (sailing), skills and settings become panels that
  slide over it (keys I, M, K...), not separate pages; the Map hub page goes. Dungeons later reuse the grid for tile-based combat.
- **Characters are 16x24** (taller than a tile), 4 directions x idle/walk/walk/act, in the Raven/emoji style (plum outline, 4-tone ramps).
- **UI enters and leaves with fades**; prompts like the bite are a big see-through title plus a bubble over the player's head.
- **An island with no field or mine of its own still farms field 1 / digs the first mine's rock** (`farming.plant(any_zone)`,
  `mining.start_run(any_site)`), so Slime Hill tests every skill. Open question for the owner: list farming/mining/foraging in Slime
  Hill's `skills` in `areas.toml` (reshuffles every skill's locations) or keep the fallbacks.

- **Free movement** (owner, 2026-11-25): walking is free (a feet collision box), not tile-locked; actions still target the tile in front.
- **One screen for now** (owner): the forest and the quarry are on the hub map, not separate screens. The forest wild and cave floors stay
  in the code for dungeons.

## Movement and work, RuneScape-like (owner, 2026-11-25, second pass)
- **Tile logic, smooth glide, click to move only** (no WASD): a click paths there (8 directions, diagonals never cut a corner) and you
  glide tile to tile at a steady pace with no stops: walk 5, run 9 tiles a second (R toggles). The camera eases after you. A cross marks
  the click (yellow: walk, red: do something).
- **Work repeats by itself with a timing bonus**: click a tree or rock and you walk up and keep swinging on the server's tick
  (`world.toml [rules].tick`) until it breaks. A beat ring closes on it each swing; Space (or a click on it) in the gold sweet spot
  reports a timing quality the server clamps: a tree takes up to +timing_bonus damage, a rock two hits. Hits faster than the tick are
  refused. Fishing re-casts by itself; the bite is its timing (Space or click to pull up).
- Dungeons later use the same grid for tile-based attacks (no free hitboxes).
- The painted island scene (`app-islands.md`) is a Dev-page test; its Tab menu and docked chat stay.

## Next (PROPOSED, 2026-11-25): each skill gets its own key game (replaces the beat ring)
Owner's design: every action starts with a click on the node (you walk up and engage it); then keys make it interesting. A slow
auto-swing keeps working while you only chat; keys are much faster. Crits are pure luck (a chance per hit, tools/stats raise it) with
big, bouncy feedback (squash, chips/sparks, a shake, a big number). The beat ring, `timing_bonus` and `good_from` go.

- **Foraging: mash Space, move the axe.** Each Space is a chop. The trunk has 3 spots (left, middle, right) with wear bars: every chop
  wears the spot it hits (damage falls off steeply), worn spots recover slowly; A / D moves the axe to the next spot (a short pause),
  where it hits full again. Server: the node keeps the 3 spots' wear; `act` takes the spot; damage = axe power x the spot's freshness;
  a cap on hits per second (mashing can't outrun it).
- **Mining: a small timing bar per swing.** A bar appears over the rock with a marker sweeping across and a window; Space when the marker
  is in the window. The tighter, centred zone does more (1, 2 or 3 hits' worth); easy windows so it grinds well. The app reports a
  quality the server clamps (the skill-check rule); the auto-swing is a plain 1-hit swing. Rock and ore get more hits to make room.
- **Fishing: cast, wait, then a short combo.** Click the water: a quick cast and a short wait; on the bite, Space hooks it and the fish's
  reel shows (its real pattern from the cast: Left, Right, Reel = Space, and ❓ steps for tougher fish). Press them in order before the
  time runs out; the rod's slack forgives a slip or two. The server replays the presses with `Cast.press` and lands it with
  `fishing.land`. Swirls still open the full fight.
- Config (`configs/world.toml`): auto-swing seconds, hits-per-second cap, spot wear/recovery, the bar's windows, crit chance and
  multiplier, combo seconds per step. Tests: spot wear and the move, the bar's quality clamp, the combo landing and failing, crits.

## Built: the world is home
The app opens on the island (`World` is always mounted in `App.tsx`); every other page is a panel over it (fades in and out), the full
scenes (fishing fight, old mine, editor) cover it; Esc goes back. The Map page is the sea map (`/sea`, `/sea/sail`).

## Next
1. A Skills panel (K) and a slimmer top bar (a HUD over the island).
2. The ancient-tree rhythm chop and a crystal-vein rare event; NPC quests; more islands' hubs; moving water and swirl art.
3. Then: the ancient-tree rhythm chop and a crystal-vein rare event; NPC quests; more islands' hubs; walk-cycle art for tiles that move
   (water, swirls).


# The World: explore a tile grid, skills live on the tiles

## Context
Today each skill is a separate page (Mine, Fishing) reached from the Map hub, and foraging, farming and smithing are not in the app yet.
The owner wants every skill playable now, and wants the game to be about **exploring**: you walk a top-down grid in each area, and the
skills happen by interacting with tiles. The ship and the sail between areas stay. Decisions from the interview (2026-11-25):

- **View:** top-down, step one tile at a time with a short glide (WASD/arrows). The mouse works too: click a tile to walk there, click a
  node next to you to act.
- **Areas:** a hand-made **hub** per island (dock, town, shore, farm, stations, NPCs) plus **generated wilds** branching off it
  (a forest, cave floors).
- **Basic loop = hits to break:** a node (tree, rock, ore) has HP from its hardness; your tool's power sets the hits; it breaks, drops
  loot, and respawns later. Grindable and fast.
- **Rare events = glowing tiles:** a marked node now and then (a fish swirl, an ancient tree, a crystal vein) that you walk to; it opens
  the full minigame. First build hooks up the **fishing fight** (it exists); the ancient-tree rhythm chop comes next.
- **Mining:** a cave entrance leads to generated **cave floors**: break rock to open paths and find ore, take the ladder down. Simple
  **push-your-luck now**: each rock broken adds pressure (shown); collapse loses the unbanked pack; climb out to bank.
- **Fishing:** face water, press to cast, a short bite-and-hook tap lands a plain fish. Glowing swirls give the full tension fight.
- **Farming:** a farm tile in the hub opens a **menu** (plots, plant, water, harvest), the existing AFK rules.
- **Smithing/crafting:** an **anvil** and a **workbench** tile in the hub open their screens.
- **Discoveries:** NPCs with dialogue on the map (quests later).
- **Maps:** I build a **tile map editor** in the app (dev only); I draw first drafts, the owner edits them.
- **Art:** a simple pixel tileset now (grass, sand, path, water, stone, walls, tree, bush, rock, ore, stations, ladder, dock).
- **Scope:** ONE island with every skill on the basic loop, then rare events.

## Design

### Data (data first)
- `configs/world.toml`: the **tile legend**: each tile kind has an id, a one-character code, a layer (`ground` or `object`), `walk`
  (bool), its sprite, and for nodes: `skill`, `hp` (hardness factor), `respawn` seconds, and a `rare` chance + the rare kind it can turn
  into. Stations/exits/NPC tiles carry an `opens` value (`farm`, `anvil`, `bench`, `cave`, `wild:forest`, `dock`, `npc:<id>`).
  Also: wild generator settings (sizes, node density per skill) and cave settings (pressure per rock, collapse curve, floors).
  `TODO(balance)` on every number.
- `configs/maps/<map_id>.json`: one file per hand-made map (written by the editor): `{id, area, width, height, ground: [rows of codes],
  objects: [rows of codes], spawn: [x, y], npcs: {"x,y": npc_id}}`. Plain rows of characters so a diff is readable.
- `cococap/registry/models.py` + `loader.py`: frozen models `TileKind`, `WorldRules`, `HandMap`; the loader reads the legend and every
  map JSON and validates them (every code is in the legend, rows are the right width, the spawn is walkable, every `opens` target
  exists, the map's area is in `areas.toml`).
- `cococap/api/devserver.py`: also reload on `configs/maps/*.json` edits.

### Rules (`cococap/services/`)
- `world.py`, a new module. In-memory `AreaVisit` per player (like `live_run` in `services/mining.py`): the map (hub or generated),
  each node's state (hp left, respawn time, rare or not, the skill object behind it), the player's tile.
  - `enter(user, map_id)`: checks the area gate (`areas.require` / `current_area`), builds the visit.
  - `act(user, pos, target)`: the client reports where it stands and the tile it acts on; the server checks the stand tile is walkable,
    the target is adjacent, and the node is up. Then it dispatches by `skill` (below). Movement itself stays in the client (no round
    trip per step); every action is checked, so walking can't mint loot (the skill-check rule).
  - `generate_wild(kind, rng, rules)` in `world_gen.py`: seeded forest (trees, bushes, a clearing, paths) and cave floors (rock mass,
    ore veins, a ladder down and up). Pure functions, testable.
- **Per skill, reuse the existing rules** (no rewrites):
  - **Foraging:** each tree node holds a `Tree` from `foraging.roll_tree(zone, ...)`; a hit subtracts `foraging.swing_power(...)`;
    at 0, `foraging.topple` + `foraging.fell_private` pays (drops, bits, xp, parts, pets, scrolls: all of it). The zone comes from the
    player's best open forest (`areas.open_location_list`).
  - **Mining:** `caves.py`: a `CaveRun` per cave trip that uses the mine site's ore tables and hardness (`MiningRules.tables_of`,
    `MineRun.hardness`/`tier` logic) per floor depth, pressure per rock broken, a shown collapse chance, a pack, and banking on climb-out
    through the same payment path as `mining.settle_run` (read it at build time and share its pay helper, not copy it).
  - **Fishing:** a water tile cast uses `fishing.cast_line(..., plain=True)` with a short bite window, and a tap in the window lands it
    through `fishing.land` (the "no fight" path for plain fish). A swirl tile starts a normal cast and the client plays the existing
    fight (`scenes/fishing/fight.ts`) as an overlay.
  - **Farming / anvil / bench / NPC:** `act` returns "open this panel"; the panels call the existing services (`farming.plant/water/
    harvest/harvest_all`, `smithing.smith/build_weapon`, `crafting.craft`).

### Server (`cococap/api/`)
- `world.py` router: `GET /world/legend`, `POST /world/enter`, `GET /world/visit`, `POST /world/act`, `POST /world/leave`; caves:
  `POST /world/cave/down`, `POST /world/cave/out`. Views in `views.py`.
- `farming.py`, `crafting.py`, `smithing.py` routers (thin, over the services) for the panels.
- `dev.py`: `GET/POST /dev/maps/<id>` reads/writes `configs/maps/<id>.json` (APP_DEV only, validated by the loader before writing).

### Client (`app/`)
- `scenes/world/WorldScene.ts`: Phaser draws the tile layers from the map + legend, the player sprite with a ~120 ms step glide, camera
  follow, node HP pips, break/respawn effects (skippable with Low effects), a glow on rare tiles. Reads the page through the bridge.
- `pages/World.tsx`: the page around it (SceneFrame, useKeys): `WASD`/arrows move, `Space`/`E` acts on the faced tile, `Esc` leaves,
  mouse click walks (BFS path) or acts. Shows the pack/pressure in caves, the bite tap prompt when fishing, loot pops, and opens panels:
  `FarmPanel.tsx`, `ForgePanel.tsx`, `BenchPanel.tsx`, `Dialogue.tsx` (portrait, text, `Space` to continue).
- `pages/MapEditor.tsx` (Dev page link, APP_DEV only): palette from the legend, ground/object layer toggle, click-drag paint, fill,
  eraser, set spawn, place NPCs, resize, Save. A plain canvas (no Phaser needed), same tile art.
- `pages/Map.tsx` stays the sail hub; picking an area enters its hub map. The old `Mine.tsx`/`StrikeBar.tsx` page stays until the owner
  OKs caves, then it is cut in a later commit.
- Tileset: `scripts/make_tiles.py` draws 16×16 pixel tiles to `app/public/art/tiles/` following the `make-emoji` skill's style rules.

### First drafts
- `configs/maps/slime_hill_hub.json`: dock, a small town with an NPC or two, the shore with fishing water, the farm tile, anvil and
  workbench, the forest path (to a generated forest wild) and the cave mouth. Every skill reachable within a minute of the dock.
  (Slime Hill's `skills` list in `areas.toml` gets foraging/mining/farming so the island is a full test island; the dev account opens the rest.)

## Build order (one commit each, on `master`, owner tests live with `./play` after each)
1. Legend + map format + loader validation + tileset + **map editor** + the draft hub map.
2. **World scene + movement + `act`**, with foraging trees on the hub and in a generated forest wild.
3. **Fishing**: the quick catch on water tiles; glowing swirls open the full fight.
4. **Caves**: generated floors, pressure, collapse, bank on climb-out.
5. **Farm, anvil, workbench panels** and **NPC dialogue**.
6. Docs: `docs/plans/app-world.md` (this plan, kept current), `STATUS.md`, `DESIGN.md` lines; trim `app-phase1-briefs.md`
   (its scene ideas become the rare events).
Next after this plan: the ancient-tree rhythm chop and a crystal-vein rare event, quests from NPCs, more islands.

Big multi-file steps (2 and 4) may go to a `worker` with the `delegate` skill; the rest inline.

## Verification
- Per step: `pytest -q -p no:cacheprovider --tb=line` on the new tests only: `tests/test_world.py` (map validation from the registry,
  `act` refuses a non-adjacent or downed node, a tree breaks after the hits its HP needs and pays once, respawn), `tests/test_caves.py`
  (pressure rises per rock, collapse loses the pack, climb-out banks once), `tests/test_api_world.py` (enter/act round trip with httpx).
  Plus `ruff check .` and `npm --prefix app run check`.
- The owner plays it with `./play` (no screenshots from me): walk the hub, chop, fish, mine down a floor and bank, plant, craft, and
  edit a map in the editor and see it reload.
