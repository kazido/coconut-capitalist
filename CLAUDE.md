# Coconut Capitalist: guide for Claude

An economy/adventure game being rebuilt as an app: a Mac app (Tauri; the same build runs in a browser) where each skill is a real-time
scene, over a Python game server and rules engine. Skills (mining, fishing, foraging, farming; combat is PAUSED), tools and smithing,
crafting, pets, shipments, quests, one shared economy. The Discord bot was cut on 2026-11-25 (it is in git history); it comes back
later as a progress/AFK companion.

This file loads every turn, so it stays short. More detail loads only when needed:
- `.claude/rules/*.md`: path-scoped rules (data model, configs/balance, DB). `.claude/skills/`: workflows (`add-item`, `remove-item`,
  `balance-check`, `delegate`, `finish-feature`, `tidy-docs`, ...).
- `docs/STATUS.md` (what is true now; read when resuming), `docs/IDEAS.md` (the owner's inbox), `docs/DESIGN.md` (the systems, short),
  `docs/DEVELOPING.md` (setup, run, architecture, DB).
- Plans go in `docs/plans/` (one file each, `Status:` line first). The direction: `docs/plans/app-first.md`; skill briefs:
  `docs/plans/app-phase1-briefs.md`. **Staleness rule:** when work merges, in the same commit delete or update its plan, fix STATUS.md
  and any doc it made wrong. History lives in git, not in docs.

## One branch, one folder (fast iteration)

- **`master` is the game.** Its checkout `/Users/ellalbrys/Coding/coconut-capitalist` is where the owner runs `./play` and where work
  happens: edit, commit, the owner sees it live. No other branches or worktrees for normal work.
- Parallel sessions all share this checkout on `master` (no worktrees, no branches): the owner tests every change together, live.
- The old Discord bot is in git history (tags `v2.0.x`, `pre-ai-original`); it comes back later as a companion.

## How to work (usage is tight)

- **Lead + sessions.** The main chat is the design lead (Opus): it talks with the owner, designs, and sends each feature to its own
  session (`start_session`, context "fresh", `use_worktree: false`, Haiku for mechanical work, Sonnet when judgment is needed). The
  owner chats with those sessions directly; the lead does not relay or wait. Several run at once, but never two on the same files.
- **Briefs are short** (~10-20 lines): goal, exact files, what done means, tests to run. A session touches only its brief's files,
  commits only those files (`git add <files>`, never `-A`), switches no branch, and is archived when done.
- Tiny changes (one or two edits) the lead just does inline.
- For a new feature, ask the owner ONE design question before building; plan mode (write the plan, get approval) only for big features.
- **The owner tests how the app plays** (`./play`). For UI layout, check it yourself cheaply: start `api-dev-alt` + `app-alt` from
  `.claude/launch.json` in the browser pane (if 8766 is taken, point the tab's `cococap.settings.apiUrl` at the port you got), log in with
  Dev account, run `scripts/ui-check.js` at 1280x800 (text report), and take a screenshot only to confirm a fix or for Phaser scenes.
- Grep to find code; read only the hunks you need, once.

## Hard rules (the owner set these)

- **Commit after every commit-worthy change without asking.** Detailed messages, ending with the harness attribution line.
- **Never push unless the owner says so.**
- **Tests, cheaply:** only the tests for what you changed, `pytest -q -p no:cacheprovider --tb=line <files>`, plus `ruff check .` and
  `npm --prefix app run check`. The full suite only when the owner asks. Early on, prefer no new tests over many: the game is young.
- Never write secrets (tokens, logins) into files, docs or commits.
- The dev save is `data/dev.db`; back it up (`data/backups/`) before anything that changes it by hand. `data/cococap.db` is the old
  bot's live save: never point the app at it.
- Scripted edits: Python string replaces or the Edit tool, not `sed -i`. Scratch files go in the session scratchpad, never the repo.

## Environment (this Mac)

- Python: `/Users/ellalbrys/Coding/coconut-capitalist/.venv/bin/python` (the venv lives in the master checkout; system python has no
  `tomllib`). Ruff: `.../.venv/bin/ruff`. Rust/cargo: `/opt/homebrew/opt/rustup/bin`. 
- `./play` (server on 8766 + app on 5175), `./play browser`, `./play stop`. Start it once: client edits are live (Vite) and the server
  reloads itself on edits to `cococap/` and `configs/*.toml` (`cococap/api/devserver.py`).

## Architecture (data first, rules without UI, thin server, thin client)

```
configs/*.toml      balance + content as data (items, tools, fishing, mining, foraging, farming, mastery, pets, shipments, ...)
cococap/registry/   models.py = pydantic (frozen) models for every config; loader.py builds the Registry (`get_registry()`) and validates links
cococap/services/   the RULES, one module per system. All take a `User`. Never import the API or the client.
cococap/models/     player state stored in the DB (skills/*.py per skill, pethouse.py, settings.py, instance.py)
cococap/db/         SQLAlchemy tables and queries; Alembic migrations in `migrations/versions/`
cococap/user.py     `User`: bits, items, tool instances, skills, settings, stats
cococap/api/        FastAPI game server: one router per skill/area, JSON views in views.py, live feed in live.py
app/                the client: src/pages (one per page), src/scenes (Phaser), src/ui (keys, motion, Icon), src/theme (tokens)
scripts/            balance.py (sims), test runners. tests/: real SQLite fixture `db`, no DB mocking; API tests use httpx.
```

**The skill-check rule:** the server rolls what is on the line when an action starts; the app plays it and reports plain numbers; the
server clamps them and decides. No client number may mint loot. Player-facing errors are `GameRuleError`s (`cococap/errors.py`).

## Style

- Plain, readable code; comments say WHY. Tests read numbers from the registry, never hard-code a configured value.
- **Any UI work: use the `ui-design` skill and `docs/UI.md` first** (fixed centred grid, equal controls, expandables, 16-colour palette, pixel fonts).
- App pages: uncluttered, one concept per page, every action has a key (shown on screen), big readable art. Tiers as TX, no rarity names in
  item labels ('Base Part (T1)'). Use the Phase 0 kit (SceneFrame, PhaserView + bridge, useKeys, Icon, motion, tokens); effects must be
  skippable with Low effects.
- Final replies: short, plain language, say what changed and what is not verified.
