Status: SUPERSEDED (2026-11-25): the walkable island is home again (`app-world.md`). Kept from this plan: the Tab menu, the docked chat
on Enter, the slim top bar. The painted scene (`pages/Island.tsx`, `configs/islands.toml`, `scripts/make_islands.py`) is a Dev-page test.

# Islands: one painted scene per island, skills are the game

## Context
The walkable tile world made movement the priority, and it never felt good enough to grind. The owner's direction (2026-11-25):
**it is not a movement game.** The heart is skills that are fun, drops that are cool and rare, and a shared chat to hang out in and show
off drops and weapons. So each island becomes **one lively painted scene** you pick spots from; each spot opens its skill's screen.

Decisions (owner interview, 2026-11-25):
- **One painted scene per island**, no walking. Spots (hotspots) on the picture: the shore, the grove, the quarry, the farm, the forge,
  the workbench, people, the dock. Keys and mouse pick a spot.
- **Each skill screen is a fast grind loop plus rare events**: a close-up scene with a simple, quick loop (press to chop, loot pops out,
  the next tree slides in); now and then a rare event shows up (a glowing tree, a swirl, a crystal vein) and plays a full minigame for
  the best drops.
- **The walkable grid stays in the code for dungeons later** (tile combat), unused by the main game for now.
- **I draw the island scenes by script** (layered pixel art from the art pipeline, with small animations); the owner may swap in
  commissioned art later (a scene is just its layers + a spot list).
- **Tab opens the main menu** with tabs (Inventory, Skills, Sea map, Settings, Dev). No more one key per screen.
- **Chat is docked**, always visible along one side of the island screen with the drop feed; **Enter** types, Esc leaves the box.

## Design

### Data
- `configs/islands.toml`: per area, its scene and spots: `[island.slime_hill]` with `[[island.slime_hill.spot]]` rows: `id`, `kind`
  (`skill:fishing`, `skill:foraging`, `skill:mining`, `farm`, `anvil`, `bench`, `npc:<id>`, `dock`), `name`, `x, y, w, h` (in the
  scene's pixel grid), `key` (1-9). Validated in the registry (known kinds, known NPCs, spots inside the scene, unique keys).
  People stay in `world.toml` `[npc.*]` (the grid reads them too); a spot names one with `npc:<id>`.
- Art: `app/public/art/islands/<id>/` layers (sky, sea, island, props) drawn by `scripts/make_islands.py` from the tile and character
  art; animated bits (water shimmer, smoke, swaying trees, birds, a fishing swirl) are drawn by the client over the layers.

### Rules (server)
Skill sessions that don't need a map. They move out of `services/world.py` into small per-skill modules that the grid then also calls:
- `services/grove.py`: the current tree (a real `foraging.Tree` of your best forest), hits = axe power, `fell_private` pays, the next
  tree is rolled; a rare chance of a glowing tree (the rhythm chop, later; until then it pays +rare_bonus).
- `services/quarry.py`: a rock face (a small grid of rock and ore, side-on), a `MineRun` under it (`break_tile`, pressure, collapse, a
  row deeper every few breaks); the minecart banks. Lifted from `world._mine` + `bank_cave`.
- Fishing: the quick cast (`fishing_fight.cast` low reach + `land_unfought`) from the shore, swirls as the rare event (the full fight,
  already built). Lifted from `world.act`'s water branch + `world.reel`.
- Farm, anvil, bench: `api/stations.py` as is.
- `api/islands.py`: `GET /island` (the current island's spots and people), `POST /island/talk` (an NPC's lines); `api/grove.py`,
  `api/quarry.py`, and the quick cast on `api/fishing.py`.

### Client
- `pages/Island.tsx` (home, replaces the World page in `App.tsx`): the scene's layers scaled to fit, animated bits, spots that glow on
  hover with their key and name, the talk box for people, the station panels, the docked chat on the right.
- Skill screens open over it (fade): `scenes/grove/`, `scenes/quarry/`, `scenes/shore/` (the quick cast; a swirl opens the existing
  fight). Each: big art, one key for the loop, loot pops, the rare event banner. The old Mine page stays until the quarry is OK'd.
- `ui/Menu.tsx`: Tab opens the menu with tabs (Inventory, Skills, Sea map, Settings, Dev); Esc or Tab closes. The per-screen keys (M,
  I, `,`) go. The top bar slims to bits, levels and the island name.
- Chat: `Feed.tsx` docked on the island screen; Enter focuses the box (Tab is the menu now).
- The World page, the grid API and the Map Editor stay in the code, reachable from the Dev tab only (for the dungeon work later).

## Build order (one commit each)
1. Tab menu + docked chat on Enter + slim top bar (the shell, works with today's screens).
2. `islands.toml` + registry + `/island` API + `make_islands.py` (Slime Hill's scene) + `Island.tsx` with spots, people, stations.
3. The grove (foraging), the shore (quick cast + swirl), the quarry (rock face + minecart), each lifted out of `world.py`.
4. Rare events: the glowing tree's rhythm chop and a crystal vein; then showing off drops in chat (share an item card).
5. Docs: STATUS, DESIGN, this plan; `app-world.md` marked as the dungeon grid.

## Verification
Per step: the tests for what changed (`tests/test_islands.py` for the spots config and API, `tests/test_grove.py`, `test_quarry.py`, the
quick-cast tests moved from `test_world.py`), `ruff check .`, `npm --prefix app run check`. The owner plays it with `./play`.
