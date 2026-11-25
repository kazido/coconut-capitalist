# Coconut Capitalist: the app

The game client. It has no rules of its own: it draws what the game server sends and sends what the player does. The server is the
bot's API in this same repo (`../cococap/api/`), so the app and the Discord bot share one save.
Plans: `../docs/plans/app-first.md` (the direction) and `../docs/plans/standalone-app.md` (the first slice).

## Play it locally

Run these from the repo root (the folder above `app/`). You need the Python `.venv` (on this machine it lives in the master checkout,
`/Users/ellalbrys/Coding/coconut-capitalist/.venv`) and Node.

1. **Start the game server** (in `../coconut-capitalist`). Either:
   - the bot with the API on: put `API_ENABLED=1` in its `.env` and start the bot as usual, or
   - the API alone, on the dev copy of the save: `DATABASE_PATH=data/dev.db <venv>/bin/python -m cococap.api`
     (never run this on `data/cococap.db` while the bot is running).
2. **Get a sign-up code:** `/applink` on Discord, or without Discord:
   `DATABASE_PATH=data/dev.db <venv>/bin/python -m cococap.api code <your discord id>`
3. **Start the app** (in `app/`): `npm install` once, then `npm run dev`, and open http://localhost:5173.
4. Sign up with a username, a password and the code. Next time just log in.

The app looks for the server at `http://127.0.0.1:8765`. Point it elsewhere with `VITE_API_URL` (in `.env.local`).

## What's in it
- **Log in / sign up** (`src/Login.tsx`): accounts are tied to a Discord save with a `/applink` code.
- **Mine** (`src/Mine.tsx`, `src/StrikeBar.tsx`): the real mine (same rules as Discord) with keys: `A`/`D` or arrows move, `Space` digs,
  `R` braces, `B` bombs, `P` pings, `L` leaves. Pressing `Space` while the marker is in the gold is a clean strike: less pressure.
- **Inventory** (`src/Inventory.tsx`) with search and a category filter.
- **Island chat** (`src/Feed.tsx`): live chat plus everyone's rare drops.
- One theme in `src/styles.css` (`:root` variables).

## Layout
`src/api.ts` (server calls, log-in token), `src/types.ts` (the JSON shapes; keep in step with `cococap/api/views.py`), one file per page.

## Checks
`npm run check` (types) and `npm run build`.
