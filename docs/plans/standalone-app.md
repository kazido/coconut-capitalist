Status: APPROVED (2026-11-24). Steps 2-6 BUILT (playable slice: log in, inventory, mine with the strike bar, chat + drop feed). Next: step 7 (packaging, hosting) and fishing.

# Standalone app (Mac, Windows, later phones)

## Goal
A real game client for Coconut Capitalist with the same menus as the bot, plus things Discord cannot do: timing and keybind
minigames, animated battles, a live chat and rare-drop feed, and one consistent, themeable UI. It grows into a 2D top-down game later
(a town you walk around, where talking to an NPC opens a menu). Players are the owner and friends for now.

**One game, two front-ends.** The app and the Discord bot share one server, one database and one save. Nothing is ported or
migrated; the bot keeps working the whole time. The app is to `cococap/services/` what `cococap/screens/` already is: a thin UI.

## Decisions (made in chat)
- **Client:** TypeScript, built with Vite, in a NEW repo next to this one (`../coconut-capitalist-app`, its own git; README there says how to run it).
  - Menus are plain DOM (Preact + CSS variables for the theme): easiest to keep consistent, works with a mouse, touch and keys.
  - Small interactive bits (the strike bar) are a canvas inside a page. Phaser joins when a scene needs it (battles, the top-down world).
  - No engine editor. Everything is code the lead writes and tests in the browser pane (screenshots, clicks, console).
- **Desktop apps:** Tauri v2 wraps the same build into Mac and Windows apps (step 7). **Phones:** the same web build in a phone
  browser, installable to the home screen (PWA). App stores are a later choice, not part of this plan.
- **Server:** FastAPI + uvicorn in THIS repo, as a new front-end folder `cococap/api/`. It runs **inside the bot's process** (one
  asyncio loop, started as a task in the bot's startup), because live runs (`_LIVE_RUNS` in `services/mining.py`) and the SQLite file
  must be shared by both front-ends. Routes only call services; no game rules in `cococap/api/` (same rule as screens).
- **Login:** username + password, for friends. Passwords hashed with argon2 (`argon2-cffi`); a random session token is sent to the
  client, and only its hash is stored. Email, resets and OAuth come later.
- **Linking to the Discord save:** players are keyed by `discord_id` (`User.get`). A new `/applink` slash command DMs a one-time code
  (10 minutes); the app's sign-up page takes username + password + code and ties the account to that Discord id. Players without
  Discord later get synthetic negative ids (no schema change).
- **Live feed and chat:** one websocket (`/ws`). It carries chat lines and the rare-drop events the bot already decides to show
  (`cococap/ui/flair.py` decides what is "rare"; the rule moves to a service function both front-ends call).

## Shape of the server (built)
```
cococap/api/
  app.py        create_app(): routers, CORS (Vite dev origins + API_CORS_ORIGINS), GameRuleError -> 400 {"error": message}, /health
  server.py     uvicorn on the bot's loop (API_ENABLED=1, API_HOST, API_PORT; default 127.0.0.1:8765)
  __main__.py   `python -m cococap.api` serves alone (fetches the bot's emoji over REST if BOT_TOKEN is set);
                `python -m cococap.api code <discord id>` prints a sign-up code (what /applink gives)
  auth.py       /auth/signup, /auth/login, /auth/logout, `current_user` (Bearer token -> Player)
  player.py     /me (wallet, skill levels), /inventory
  mining.py     /mining/sites (+ a hint when no mine is open here), /run, /start, /move, /dig {strike}, /bomb, /brace, /ping, /leave.
                The app keeps the player's MineRun like the Discord screen does; a finished run is settled at once and rare finds go to the feed.
  live.py       /ws?token=: chat, rare drops, who is online (in memory)
  views.py      game objects -> JSON (icons are Discord CDN urls of the bot's emoji, else the plain glyph)
cococap/services/app_accounts.py   the account rules (argon2 passwords, hashed tokens and codes, 30-day sessions, 10-minute codes)
cococap/exts/core/applink.py       /applink: an ephemeral one-time code
migrations/versions/0020           app_accounts, app_sessions, app_link_codes
```
Tests: `tests/test_api_app.py`, `tests/test_api_accounts.py`, `tests/test_api_mining.py`.

## The first slice (done = the owner and a friend can do this on two computers)
1. Sign up with a code from `/applink`, log in, stay logged in.
2. See their real bits and inventory, with the same emoji art (served from `art/` output).
3. Do a full mine with the new timing minigame (below), settle it, and see the haul.
4. A rare drop shows up live in the other player's feed, and they can chat about it.

**Timing minigame (built):** a marker sweeps a bar; pressing Space as you dig scores 0..1 by how close it is to the gold sweet spot
(which moves each dig). `MineRun.dig(strike)` takes up to `descent.strike_shave` off that dig's pressure (clamped server-side; a Discord dig
is a miss). Numbers: `strike_shave`, `strike_window`, `strike_seconds` in `configs/mining.toml [descent]`, sent to the client in the run.

**Found while testing:** mining opens at Rust Belt (area 3), so a new player's first skills are fishing and combat. The app shows the
area hint; `data/app-play.db` is a copy of the owner's save sailed to Rust Belt for trying the app. Fishing and the Map/ship come next.

## Build order (each step is its own commit, tests with it)
1. **Plan approved** (this file) and the open questions answered.
2. **API skeleton: BUILT.** `cococap/api/` (`app.py`: `/health`, GameRuleError -> 400, CORS for the Vite dev origins plus
   `API_CORS_ORIGINS`; `server.py`: served on the bot's loop from `setup_hook` when `API_ENABLED=1`, `API_HOST`/`API_PORT`, default
   127.0.0.1:8765; `python -m cococap.api` runs it alone for client work). Tests: `tests/test_api_app.py`.
3. **Accounts: BUILT.** add `argon2-cffi`; tables + migration (back up `data/cococap.db` first), `/applink` command, sign-up/log-in/log-out routes.
   Tests: wrong code, expired code, duplicate username, bad password, token expiry. Mutation-check the password check.
4. **Client repo: BUILT.** Vite + TS + Preact (no Phaser yet), theme tokens, log-in page, a Home page with bits and inventory, an API client
   module. Checked in the browser pane against a local server.
5. **Mining: BUILT.** routes over `MineRun`, the mine page (rows, pressure gauge, risk, buttons + keybinds: arrows move, Space digs,
   B bombs, R braces, L leaves), then the strike minigame (service change + config + tests that read the numbers from the registry).
6. **Live: BUILT.** websocket hub, chat panel, rare-drop events ("rare" is `cococap/ui/flair.py::level`, the bot's own rule; it has no discord imports).
7. **Package:** Tauri v2 builds for Mac and Windows; the PWA manifest for phones. Hosting so friends can connect (see `docs/HOSTING.md`,
   still unbuilt: needs the owner's server/domain account).

After the slice, every other system follows the same pattern (routes over a service, one client page): fishing (a real reel
minigame), foraging, farming, combat (animated turns first), then the top-down town as a new client scene.

## Not in the app yet
Wyrmholes (the haul is banked, but the hole cannot be entered), the scarab, level-up reward screens, travel/ship, every other skill.

## Open questions for the owner (defaults in use until answered)
1. **Strike minigame:** "a bonus for skill, never a penalty", so Discord players are not worse off. (Default: yes.)
2. **Branch:** CLAUDE.md names a `design` branch, but this machine only has `master`. (Default: build on `master`; no new branch
   without asking.) The client repo is `main`, local only, no remote yet.
3. **Name** of the client repo/app. (Default: `coconut-capitalist-app`.)
