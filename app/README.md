# Coconut Capitalist: the app

The game client. It has no rules of its own: it draws what the game server sends and sends what the player does. The server is the
bot's API in this same repo (`../cococap/api/`), so the app and the Discord bot share one save.
Plans: `../docs/plans/app-first.md` (the direction) and `../docs/plans/standalone-app.md` (the first slice).

## Play it locally

From the repo root: `./play` (the Mac app, live: edits to `app/src` show up instantly) or `./play browser`. Run `./play` again to
restart after server changes (`cococap/`, `configs/`); `./play stop` stops it. It serves the dev save `data/dev.db` on port 8766 and the
app on 5175. Sign-up code without Discord: `DATABASE_PATH=data/dev.db <venv>/bin/python -m cococap.api code <discord id>`.
The server address is a setting (Settings, or "Server:" under the log-in box). `npm run mac` builds the debug `.app`.

## What's in it
- **Log in / sign up** (`src/Login.tsx`): accounts are tied to a Discord save with a `/applink` code.
- **Mine** (`src/Mine.tsx`, `src/StrikeBar.tsx`): the real mine (same rules as Discord) with keys: `A`/`D` or arrows move, `Space` digs,
  `R` braces, `B` bombs, `P` pings, `L` leaves. Pressing `Space` while the marker is in the gold is a clean strike: less pressure.
- **Inventory** (`src/Inventory.tsx`) with search and a category filter.
- **Island chat** (`src/Feed.tsx`): live chat plus everyone's rare drops.
- The design system and where everything lives: `../docs/plans/app-first.md`, "Phase 0: what was built".

## Layout
`src/api.ts` (server calls, log-in token), `src/types.ts` (the JSON shapes; keep in step with `cococap/api/views.py`), one file per page.

## Checks
`npm run check` (types) and `npm run build`.
