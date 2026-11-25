Status: APPROVED (2026-11-24). Step 2 (API skeleton) BUILT on master; next: step 3 (accounts).

# Standalone app (Mac, Windows, later phones)

## Goal
A real game client for Coconut Capitalist with the same menus as the bot, plus things Discord cannot do: timing and keybind
minigames, animated battles, a live chat and rare-drop feed, and one consistent, themeable UI. It grows into a 2D top-down game later
(a town you walk around, where talking to an NPC opens a menu). Players are the owner and friends for now.

**One game, two front-ends.** The app and the Discord bot share one server, one database and one save. Nothing is ported or
migrated; the bot keeps working the whole time. The app is to `cococap/services/` what `cococap/screens/` already is: a thin UI.

## Decisions (made in chat)
- **Client:** TypeScript, built with Vite, in a NEW repo next to this one (`../coconut-capitalist-app`, its own git).
  - Menus are plain DOM (Preact + CSS variables for the theme): easiest to keep consistent, works with a mouse, touch and keys.
  - Action is a Phaser 3 canvas mounted inside a menu page: minigames, battles, later the top-down world.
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

## Shape of the server
```
cococap/api/
  app.py        FastAPI app, CORS for the client's origin, error handler: GameRuleError -> 400 {"error": message}
  auth.py       sign-up (with link code), log-in, log-out, current-user dependency (token -> User)
  schemas.py    pydantic response models (what the client sees; never DB rows)
  routes/       one module per system, starting with me.py (profile, bits, inventory) and mining.py
  live.py       websocket hub: connected clients, chat, broadcast(drop_event)
cococap/db/tables.py   + AppAccount(username unique, password_hash, discord_id, created), AppSession(token_hash, discord_id, expires)
migrations/versions/   + one Alembic migration for the two tables
```
Mining runs map onto the existing state machine (`MineRun` in `services/mining.py`): `POST /mining/start` (`start_run`),
`POST /mining/move|dig|bomb|brace|leave`, `GET /mining/run` (the visible rows, pressure, risk), `POST /mining/settle` (`settle_run`).
The run stays in server memory exactly as it does for the bot, so the server is the source of truth and the client only draws it.

## The first slice (done = the owner and a friend can do this on two computers)
1. Sign up with a code from `/applink`, log in, stay logged in.
2. See their real bits and inventory, with the same emoji art (served from `art/` output).
3. Do a full mine with the new timing minigame (below), settle it, and see the haul.
4. A rare drop shows up live in the other player's feed, and they can chat about it.

**Timing minigame (proposal, owner decides):** each dig shows a strike bar; pressing Space (or tapping) in the sweet spot is a clean
strike that adds less pressure, a miss adds the normal amount. It is a bonus for skill, never a penalty (the Discord button = a miss),
so the two front-ends stay fair. Needs one optional argument on `MineRun.dig` (`strike: float` 0..1, the client's timing quality,
clamped and capped server-side) and a `[mining.strike]` table in `configs/mining.toml` (sweet-spot size, pressure shave).

## Build order (each step is its own commit, tests with it)
1. **Plan approved** (this file) and the open questions answered.
2. **API skeleton: BUILT.** `cococap/api/` (`app.py`: `/health`, GameRuleError -> 400, CORS for the Vite dev origins plus
   `API_CORS_ORIGINS`; `server.py`: served on the bot's loop from `setup_hook` when `API_ENABLED=1`, `API_HOST`/`API_PORT`, default
   127.0.0.1:8765; `python -m cococap.api` runs it alone for client work). Tests: `tests/test_api_app.py`.
3. **Accounts:** add `argon2-cffi`; tables + migration (back up `data/cococap.db` first), `/applink` command, sign-up/log-in/log-out routes.
   Tests: wrong code, expired code, duplicate username, bad password, token expiry. Mutation-check the password check.
4. **Client repo:** Vite + TS + Preact + Phaser scaffold, theme tokens, log-in page, a Home page with bits and inventory, an API client
   module. Checked in the browser pane against a local server.
5. **Mining:** routes over `MineRun`, the mine page (rows, pressure gauge, risk, buttons + keybinds: arrows move, Space digs,
   B bombs, R braces, L leaves), then the strike minigame (service change + config + tests that read the numbers from the registry).
6. **Live:** websocket hub, chat panel, rare-drop events from a shared service function (the bot's flair uses the same one).
7. **Package:** Tauri v2 builds for Mac and Windows; the PWA manifest for phones. Hosting so friends can connect (see `docs/HOSTING.md`,
   still unbuilt: needs the owner's server/domain account).

After the slice, every other system follows the same pattern (routes over a service, one client page): fishing (a real reel
minigame), foraging, farming, combat (animated turns first), then the top-down town as a new client scene.

## Open questions for the owner (defaults in use until answered)
1. **Strike minigame:** "a bonus for skill, never a penalty", so Discord players are not worse off. (Default: yes.)
2. **Branch:** CLAUDE.md names a `design` branch, but this machine only has `master`. (Default: build on `master`; no new branch
   without asking.)
3. **Name** of the client repo/app. (Default: `coconut-capitalist-app`.)
