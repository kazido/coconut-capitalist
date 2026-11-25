Status: READY (2026-11-25). Briefs for the Phase 1 skill agents of `app-first.md`. The lead starts them (3-5 at once), one per skill,
each in its own worktree on a short branch off `app` (`app-fishing`, `app-mining`, ...), and merges them into `app` after review.

# Phase 1 briefs: every skill becomes a real-time scene

## Read first (every agent)
- `CLAUDE.md` (the "This folder" section), `docs/plans/app-first.md` (the skill's paragraph in "The skills, rethought" and the
  "Phase 0: what was built" list), `app/README.md`.
- Your skill's section of `docs/DESIGN.md` (Grep the heading; never read the file whole).
- **Step 1 is a one-page design note** in `docs/plans/app-<skill>.md` (what the player sees, the keys, what the server rolls and
  what the client reports, what changes in the service, 3-5 open questions). The owner approves it before you build.

## Rules (all agents)
- **The skill-check rule:** the server rolls what is on the line (fish, ore, tree, enemy) when the action starts; the client plays it
  and sends back plain numbers (timing quality 0..1, hits landed, a path); the server clamps them and decides the result. No client
  number may mint loot. Rules live in `cococap/services/`, never in the API or the client. Tests read numbers from the registry.
- **Use the Phase 0 kit, do not invent your own:** `SceneFrame` (keys corner, how-to card, pause on Esc), `PhaserView` + a `bridge`
  object, `useKeys` (never a raw `keydown` listener), `Icon`/`ItemIcon`, `ui/motion.ts`, tokens in `theme/tokens.css` (no raw
  colours). Every effect must be skippable with Low effects (`useScene().lowEffects`) and nothing gameplay-critical may be visible
  only through a shader.
- **Owned files** (yours alone): `cococap/services/<skill>*.py`, `configs/<skill>.toml`, `cococap/api/<skill>.py`,
  `app/src/scenes/<skill>/`, `app/src/pages/<Skill>.tsx`, `tests/test_<skill>*.py`, `tests/test_api_<skill>.py`.
  **Shared files, small appends only, land fast:** `configs/items.toml`, `cococap/registry/models.py`, `cococap/api/app.py` (one
  router line), `cococap/api/views.py`, `app/src/App.tsx` (one route), `app/src/router.ts` (one page id), `app/src/skills.ts`
  (set your skill's `page`), `app/src/types.ts`, `app/src/styles.css` (a section of your own at the end).
- **No Discord on `app`:** the bot's code was cut from this branch (2026-11-25; it lives on `master` and in git history). Build for the app only.
- **Testing:** the owner tests the app themself (`./play`; client edits are live, run `./play` again after server changes). Do NOT
  take screenshots or drive the browser. Run only your targeted Python tests: `pytest -q -p no:cacheprovider --tb=line <files>` with
  `/Users/ellalbrys/Coding/coconut-capitalist/.venv/bin/python -m`, plus `ruff check .`, plus `npm --prefix app run check`.
- Commit after each commit-worthy change on your branch; never push; never touch `master`.
- **Done means:** the design note is approved, the scene is playable start to finish with keys only, it pays through the service,
  the tests pass, `app/README.md` lists the scene and its keys, and your plan file says what is left.

---

## 1. Fishing: cast, bite, fight (first: a new player's first skill)
- **Owns:** `services/fishing*.py`, `services/stats_fishing.py`, `configs/fishing.toml`, `api/fishing.py`, `scenes/fishing/`,
  `pages/Fishing.tsx`, `tests/test_fishing*.py`, `tests/test_api_fishing.py`.
- **Play:** hold `Space` to charge a cast (power = distance = which fish are in range); watch the bobber; a bite is a splash, react
  fast; the fight is a tension bar: hold `Space` to reel, release when the line strains. Fish behaviour comes from data (darters,
  sulkers, runners). Tells and boss twists return as fight moves (Mirror flips keys, Fog hides the bar). A snapped line loses the
  fish. Radar, books, quests and records stay.
- **Server:** `POST /fishing/cast {power}` rolls the fish in range and returns its fight profile; `POST /fishing/land {reeled,
  strain_peaks, seconds}` (plain numbers, clamped) decides caught/snapped and pays through the service.
- **Shader idea:** water shimmer under the bobber.
- **Tests:** cast range picks only fish of the water's table in range; a fight report can never land a fish the cast did not roll; a
  snap pays nothing; records/quests still count a catch.

## 2. Mining: the Delve
- **Owns:** `services/mining.py` (+ its helpers), `services/stats_mining.py`, `configs/mining.toml`, `api/mining.py`,
  `scenes/mining/` (keep `scenes/mine/MineBackdrop.ts` or move it in), `pages/Mine.tsx`, `pages/StrikeBar.tsx`, `tests/test_mining*.py`,
  `tests/test_api_mining.py`.
- **Play:** the shaft side-on, a little miner moving through rock in real time: `A`/`D` move, `S` digs down, `Space` swings (the strike
  bar already freezes and shows how it landed: keep that). Rock has hardness (hits to break); ore glints near the lantern; pressure
  builds, the shaft creaks and drips dust; braces are props you place; bombs blow a hole; checkpoints are ledges; the vault is the floor;
  wyrmholes are portals you may jump into. Push-your-luck stays the heart.
- **Server:** `MineRun` stays the source of truth; each swing reports a strike quality (already clamped 0..1); hits-to-break come from
  hardness in the config. Wyrmholes need an app flow (today the app banks the haul and says "not in the app yet").
- **Tests:** hardness from the config; a strike never counts for more than perfect (exists); collapse still loses the pack; wyrmhole
  run settles once.

## 3. Foraging: read the grain, chop to the rhythm
- **Owns:** `services/foraging.py`, `services/party_tree.py`, `services/releaf.py`, `services/stats_foraging.py`,
  `configs/foraging.toml`, `api/foraging.py`, `scenes/foraging/`, `pages/Foraging.tsx`, `tests/test_foraging*.py`,
  `tests/test_api_foraging.py`.
- **Play:** a tree shows its grain; each grain wants a chop (`W` overhead, `A`/`D` side cuts, `S` undercut: the existing grain/style
  data). Chops land on a beat; a combo meter grows on good hits; the tree cracks and falls (leaves, chips). Community and party trees
  become live: other players' chops land on the same tree over the websocket (`cococap/api/live.py`, add a message type).
- **Server:** the tree and its grains are rolled at start; the client reports each chop as (style, timing 0..1); the server scores it.
- **Tests:** a wrong style scores nothing; combo is capped by the config; a party tree's progress is shared and paid once.

## 4. Combat: turn-based with action commands (combat is PAUSED in the bot: confirm with the owner before starting)
- **Owns:** `services/combat.py`, `services/dungeon.py`, `services/party_boss.py`, `services/bestiary.py`, `configs/combat.toml`
  (+ enemies/drop tables), `api/combat.py`, `scenes/combat/`, `pages/Combat.tsx`, `tests/test_combat*.py`, `tests/test_api_combat.py`.
- **Play:** keep the turn engine and classes; add timing: press on the beat as your attack lands for bonus damage, press as the enemy
  swings to block or parry. Classes feel different (Melee charges, Archer aims a reticle, Wizard traces a rune, Tank parries). Enemy
  kinds make classes matter. Dungeons become a small map you walk.
- **Server:** the engine resolves each turn; the client sends (action, timing 0..1); bonus/parry come from clamped timing.
- **Tests:** timing bonus capped; a parry needs the enemy's telegraphed move; drops only from the enemy's table.

## 5. Farming: your plot, alive
- **Owns:** `services/farming.py`, `services/market.py`, `services/stats_farming.py`, `configs/farming.toml`, `configs/market.toml`,
  `api/farming.py`, `scenes/farming/`, `pages/Farm.tsx`, `tests/test_farming*.py`, `tests/test_api_farming.py`.
- **Play:** a small top-down farm you walk (arrows); till, plant, water (a short timing pour: too little or too much matters),
  harvest with a sweep. Rain, blessings and anomalies are visible weather. It grows while you are away (the bot reports and can
  harvest/replant). The Farmer's Market is a stall with a quick haggle (timing/guess).
- **Server:** plots and growth stay in the service (real time); the pour reports an amount 0..1 the server judges; harvest pays.
- **Tests:** watering quality changes yield only within the configured range; offline growth matches the clock; haggle capped.

## 6. Smithing / Forge: hammer and pour
- **Owns:** `services/smithing.py`, `services/forge.py`, `services/enchanting.py`, `configs/smithing.toml`, `configs/forge.toml`,
  `api/smithing.py`, `scenes/smithing/`, `pages/Forge.tsx`, `tests/test_smithing*.py`, `tests/test_forge*.py`, `tests/test_api_smithing.py`.
- **Play:** a hammer-on-the-anvil timing game for quality (a heat bar + strikes; strike while the metal is hot), imbuing as a pour.
- **Shader idea:** heat haze over the forge.
- **Server:** the recipe and its inputs are checked and taken at start; strikes report timing 0..1; quality is decided by the service.
- **Tests:** inputs are taken once; quality is within the configured tiers; a failed forge follows the existing rule.
