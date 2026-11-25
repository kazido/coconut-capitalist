Status: approved direction (owner, 2026-11-25). Godot repo not created yet: the owner makes it in the editor, then sessions are briefed into it.

# Moving the client to Godot

## Why
The owner spent too long steering how the Preact/Phaser app looks through prompts. In Godot the owner builds the look themselves
(scenes, sprites, animation, particles, shaders) and Claude sessions write the logic (GDScript, networking, data). Vibe-coding the
visuals stops; the owner owns the look.

## Decisions
- **The Python server stays the referee for everything.** Players will trade, chat, run dungeons and gather (e.g. trees) together, and that
  only works with one authoritative server: it runs fights and gathering, decides loot, xp and trades, and sends the same state to everyone
  in a party. Godot shows and animates that state and sends choices (move, skill, aim, press quality). The skill-check rule stays:
  no client number mints loot.
- **Separate repo** for the Godot project, a sibling folder of this one (e.g. `../coconut-capitalist-godot`). This repo keeps the server,
  configs, tests and design docs; the Godot repo keeps only the client.
- **The owner creates the project** in the Godot 4 editor, then opens agents in that folder. The owner knows the basics (scenes, nodes,
  signals, GDScript), so explanations stay short.
- **Roles:** the owner builds scenes, art, animation and feel in the editor; sessions write scripts, the API client, data models and tests,
  and never restyle what the owner made without being asked.
- The Preact app (`app/`) stays runnable as a dev/admin tool until Godot covers it, then is retired. No new feature work goes into it.

## Architecture
```
Godot client (new repo)                      Python server (this repo, unchanged rules)
  autoload Api.gd   -- HTTPS JSON ---------->  FastAPI routers in cococap/api/
  autoload Live.gd  -- websocket /ws ------->  live.py (chat, drops, presence; later party/dungeon state)
  scenes/ (owner-built) + scripts/            services/ (rules), configs/*.toml (data), SQLite/Alembic
```
- Auth: `POST /auth/login` (and `/auth/signup`) returns a token; every call sends `Authorization: Bearer <token>`. `/auth/logout`.
- Server: `./play` starts it on 8766 (`cococap/api/devserver.py` reloads on code/config edits). Godot points at `http://localhost:8766`.
- Errors: rule errors come back as `GameRuleError` JSON; show them as in-game notices.

## API the client needs (current routes)
- Player: `GET /me`, `GET /inventory`, `POST /tools/equip`, `GET /art/tool/{kind}/{base}/{trim}.png` (rendered tool images).
- Items: `GET /items/{id}`, `POST /items/{id}/sell`.
- Areas: `GET /areas`, `GET /areas/{id}` (skills, named locations, locks), `POST /areas/{id}/travel`.
- Bestiary: `GET /bestiary`.
- Combat (tile tactics): `POST /tactics/start`, `GET /tactics/state`, `POST /tactics/act`, `POST /tactics/press`, `POST /tactics/forfeit`.
- Mining: `/mining/sites`, `/run`, `/start`, `/move`, `/dig`, `/bomb`, `/brace`, `/ping`, `/leave`.
- Fishing: `/fishing/waters`, `/line`, `/cast`, `/hook`, `/land`.
- Stations: `/farm` (+ `plant`, `water`, `harvest`, `buy-plot`), `/bench` + `/bench/craft`, `/anvil` + `/anvil/smith`.
- Live: websocket `/ws` (chat, drop, presence, history).
- Dev: `/dev/*` (money, item, tool, level, area, cooldowns) for testing.
- Shelved, do not port: `/world/*` (top-down world), `/island`.
Read the exact request/response shapes from the routers and `cococap/api/views.py` when building each screen.

## Assets to bring over
- Item, enemy, area and location art: `app/public/art/` (index: `app/src/art-manifest.json`). Copy, keep names; import with
  filter off (pixel art) in Godot.
- Sound: `app/public/sfx/*.m4a` (chop, perfect, good, missed, miss, loot, rare, open, close, crash). Convert to .ogg/.wav for Godot.
- Font: Monogram, `app/public/fonts/monogram.ttf` (CC0), at whole 16px multiples.
- UI rules still apply as taste, not code: `docs/UI.md` (fixed centred layout, no mouse scrolling: paginate, every action has a key,
  palette, effects skippable on Low effects).

## Design already decided (port these, the owner liked them)
- **Tile combat:** `docs/plans/tile-combat.md` (5x10 board, per-skill patterns, speed meter, plan move+aim then READY, charged-hit telegraph,
  crit/block presses, reach highlights and a glowing path, hit stop/flash/shake/VFX/numbers). Server side is `services/tactics.py`.
- **Left sidebar on Tab** over the game (game keeps its keys): Bag as compact rows, Bestiary, Tools, Skills, Settings; a detail pane
  beside it, always shown while open; paging at the top; no scrolling.
- **Areas:** 7 areas from `configs/areas.toml`, each listing its skills and named locations from `configs/locations.toml` with art and locks.
  Slime Hill is fishing + combat only.
- Top bar: bits + borderless skill pills with a small xp flash.

## Milestones
1. **Spike (1-3 days):** owner makes the project; a session adds `Api.gd` (login, token, JSON, errors) and `Live.gd`, a login screen and a
   battle scene that plays a real `/tactics` fight with the owner's sprites. Decide go/no-go on feel.
2. **Combat parity (about 1-2 weeks of sessions):** everything in tile-combat.md, with effects done in Godot.
3. **Shell:** top bar, Tab sidebar (Bag, Bestiary, Tools, Skills, Settings), area travel.
4. **Skills:** mining, fishing, then foraging/farming/stations.
5. **Multiplayer:** chat UI on `/ws`, then party dungeons and shared gathering (server work: put party/dungeon state on the websocket).
6. Retire `app/`.

## For the Godot repo's CLAUDE.md (copy in when the repo exists)
- The server is `../coconut-capitalist`; never put game rules or loot math in GDScript. Read API shapes from its routers.
- The owner owns scenes and visuals: edit `.tscn` files only when asked; prefer scripts that attach to the owner's nodes.
- Small GDScript files, typed (`var hp: int`), signals over polling, one autoload per service (Api, Live, Settings).
- Run the server with `./play` in the server repo. Commit after each change; never push unless asked.

## Server-side follow-ups this move needs (this repo)
- CORS/auth already work for the Vite client; check that Godot's HTTPRequest (desktop) needs no CORS, and that web exports are allowed.
- Party/dungeon state over `/ws` (later, milestone 5).
