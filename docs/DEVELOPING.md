# Developing Coconut Capitalist

Setup, running, tests, architecture and the database. (The overview is in the [README](../README.md); systems in [DESIGN.md](DESIGN.md).)

## Setup (this Mac)

- Python 3.12 venv: `/Users/ellalbrys/Coding/coconut-capitalist/.venv` (`uv venv --python 3.12 && uv pip install -e ".[dev]"`).
- Node for the client: `npm --prefix app install` (`./play` does it the first time).
- Rust/cargo for the Mac app (Tauri): Homebrew rustup in `/opt/homebrew/opt/rustup/bin` (`./play` puts it on PATH).
- A save to play on: `data/dev.db` (backups in `data/backups/`). `data/cococap.db` is the old bot's save: never point the app at it.

## Run

```bash
./play            # the game server (port 8766) + the Mac app in dev mode (5175); run again to restart
./play browser    # the same, in the browser
./play stop
```

Start it once. Client edits (`app/src`) show up live; the game server restarts itself on edits to `cococap/` or `configs/*.toml`
(uvicorn `--reload`, `cococap/api/devserver.py`; a reload forgets a run in progress). Work happens on `master`, in this folder. `APP_SKIP_PASSWORD=1` (the default in
`./play`) lets any password log in to an existing username. A sign-up code for a save: `DATABASE_PATH=data/dev.db <venv>/bin/python -m cococap.api code <id>`.

## Check

```bash
ruff check .
npm --prefix app run check
pytest -q -p no:cacheprovider --tb=line tests/test_<what you touched>*.py
```

Run only the tests for what you changed; the whole suite only when asked.

## Architecture

Dependencies only point down:

```
app/                           The client (Vite + TS + Preact; Phaser scenes; Tauri). No rules: draws what the server sends.
cococap/api/                   FastAPI game server: thin routes, JSON views (views.py), live chat/drop feed (live.py).
cococap/services/              Game rules, one module per system. Take a `User`, return plain data.
cococap/user.py + cococap/db/  The only code that reads/writes player data (atomic SQL, tables, queries).
cococap/registry/ + configs/   Typed, validated game data (pydantic models in registry/models.py; loader.py checks links).
```

- **Items** come in two kinds. *Stackables* (ore, fish) are counters. *Instances* (tools, parts) are rows that store only what is unique
  (rolled stats, enchants); `services.equipment.effective_stats()` combines them with the registry template.
- **Randomness is injected** (`random.Random`), so tests can fix outcomes. **Balance lives in `configs/*.toml`** (`TODO(balance)` = a guess).
- **The skill-check rule** (see DESIGN.md): the server rolls, the app reports plain clamped numbers, the server decides.

## Database

One SQLite file. Change the schema in `cococap/db/tables.py`, then:

```bash
DATABASE_PATH=/tmp/scratch.db alembic revision --autogenerate -m "what changed"
```

Review the file in `migrations/versions/`. The server applies pending migrations at startup, and a test fails if `tables.py` and the
migrations disagree. One server process per database file.

## Not in git

`.env`, `data/` (saves and backups), `configs/local/*.toml` (private balance tuning), `art/out/`, `art/local.toml`, `art/vendor/` (the
licensed icon pack). Never write secrets into files, docs or commits.
