# Status: what is true now

Short on purpose. When work merges, remove its line here and delete its plan; never keep a changelog (use `git log`).
Systems: `docs/DESIGN.md`. Setup: `docs/DEVELOPING.md`. Working rules: `CLAUDE.md`. Reset 2026-11-25 (the project restarted as an app; one branch, `master`, and `./play` hot-reloads).

## Built
- **The app** (`app/`, Vite + Preact + Phaser, Tauri for the Mac): log-in, the Map hub, inventory with item cards and selling, island chat
  and the drop feed, settings, key sheet. Design system and scene kit: `docs/plans/app-first.md`, "Phase 0: what was built".
- **Mining** in the app: the bot's mine rules with keys and a strike bar (the Delve scene is Phase 1 step 2).
- **Fishing** in the app: charge a cast, hook the bite, tension fight with runs to steer (`docs/plans/app-fishing.md`).
- **The game server** (`cococap/api/`) over the kept rules (`cococap/services/`).
- **Keys and menu**: Tab opens the menu (tabs: Inventory, Skills, Sea map, Settings, Dev; Q/E switch), Enter types in chat (docked beside
  the island), Esc goes back.
- **The walkable island is home** (`docs/plans/app-world.md`): Slime Hill's 64x44 grid. Click to walk (paths, steady glide, R runs);
  click a tree, rock, the water, a person or a station to walk up and work it: a slow auto-swing, keys much faster (trees: mash
  Space, A/D to a fresh spot; rocks: a timing bar; fishing: hook on the bite, then a short reel combo). Crits are luck. The quarry, the farm/anvil/workbench panels, the talk box, the dock (sea map) as before.
- Dev page: the Map Editor and the retired painted island scene.

## Cut (2026-11-25; in git history, tags `v2.0.x`)
The Discord bot (screens, cogs, UI, emoji upload, channel janitor), the minigames and casino (to be redesigned), the one-time Mongo import,
and the Discord-era plans and design log.

## Plans (`docs/plans/`)
- `app-world.md`: the world grid (building; decisions recorded there). `app-first.md`: the direction and build order. `app-phase1-briefs.md`: one brief per skill (next: mining, foraging, farming, smithing;
  combat is paused). `app-fishing.md`: built; owner play-test and `[fight]` tuning next.

- App dev tools: `./play` runs with `APP_DEV=1`, so the log-in page has a Dev account button (save `devplayer`, id 900000000000000001) and a Dev page (`cococap/api/dev.py`, `app/src/pages/Dev.tsx`): bits/tokens/luckbucks, any item, tools, skill levels, jump to any area, reset cooldowns, empty bag. Cheats refuse every save but the dev one.

## Known open items
- The test suite was trimmed with the bot but not re-run since the cut; expect a few failures in tests that drew pictures for Discord or
  counted casino stats (`test_stats_misc`, `test_mastery` path picture, `test_foraging` flair) and in `test_extract` (art source files).
- Accounts still sign up with a one-time code for an existing save id (`python -m cococap.api code <id>`): a plain sign-up comes later.
- Balance is guesses (`TODO(balance)` in the configs).
