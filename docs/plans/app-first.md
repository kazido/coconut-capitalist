Status: APPROVED (2026-11-25). Since 2026-11-25 the app IS `master` (the `app` branch and `../coconut-capitalist-next` are gone; the
Discord bot was cut, companion later in Phase 3); the workspace notes below are history, all five decisions yes. **Phase 0 BUILT (2026-11-25)**; Phase 1 next (briefs: `app-phase1-briefs.md`). Work happens on the `app` branch in `../coconut-capitalist-next`. Builds on `standalone-app.md` (the slice is built).

# App first: Coconut Capitalist becomes a Mac app (and the bot becomes its companion)

## The direction (owner, 2026-11-25)
- **Players play in the app.** Every skill is rethought as a fun, real-time, keyboard-first experience: minigames, timing, animation.
- **The Discord bot becomes a companion:** check your progress, collect and start AFK things (pets, shipments, crops, auto-miner),
  get pinged when something is ready. No more active skilling on Discord.
- **A world to discover:** areas you sail to, each with several skills at a range of difficulties (see "World" below), NPCs, and the
  owner's story. Skills are *discovered* in the world, not just listed. "My perfect version of Skyblock", without its problem of
  every player being sorted onto a different island by progress.
- **Look and feel:** big art, custom fonts, custom animations, a gorgeous inventory, readable and understandable everywhere.
- **Targets: Mac, Windows and the browser, from one codebase.** The app IS a web page: the browser build is the same code served
  from a web host (no install, works for anyone with the link), and Tauri wraps that same page as a native Mac and Windows app.
  Mac first for testing. Phones later (the browser build already runs there; touch controls come with it).
- **Shaders are in.** Light WebGL effects (water shimmer, heat haze in the forge, glow on rare items, a CRT/pixel filter, lantern light
  in the mine, a screen-wide colour grade per area) run in all three targets: Phaser's WebGL renderer and post-FX pipelines handle them.
  Rule: every effect has a "low effects" setting off-switch, and nothing gameplay-critical is only visible through a shader.

## Where it lives (recommendation)
**One repo, a new long-lived `app` branch, checked out in a new folder: `../coconut-capitalist-next`.** That folder is the "new
directory and new workspace": open it as its own Claude workspace.

Why not a brand new repo: the game rules (`cococap/services`), configs, registry, 1,600 tests and 20 migrations ARE the engine. A new
repo would mean copying them and then fixing every bug twice. Why not `master`: revamping skills will break the bot's skill screens on
purpose (the bot is becoming a companion), and `master` runs the live bot and holds `data/`. On a branch, `master` keeps running the
current bot untouched until the app is ready; then `app` merges and the bot's skill pages are trimmed in the same release.

```
../coconut-capitalist-next/        (git worktree of this repo, branch `app`)
  cococap/                         the engine (services, registry, models, db) + api/ (the app's server) + exts/ (the bot)
  configs/                         all game data
  app/                             the client (moved in from ../coconut-capitalist-app, which is then archived)
    src/                           Preact UI: shell, pages, design system
    src/scenes/                    real-time scenes (Phaser): mine, fishing, chopping, combat...
    src-tauri/                     the Mac app wrapper (Tauri v2)
    public/art/                    item and world art, exported from art/ (bundled: the app works offline from Discord's CDN)
  data/dev.db                      a dev copy of the save (never the live data/cococap.db)
  tests/                           Python tests (rules + API); app/ has its own checks
```
Monorepo on purpose: a skill revamp changes the rule, the API and the screen together, in one commit, tested together.
`master` stays the 3-branch rule's stable branch; `app` takes the place of `design` while this runs (design work moves to `app`).

## Architecture rules (unchanged, plus three new ones)
1. Rules stay in `cococap/services` (no UI, no Discord). The server is the source of truth for anything that pays: rolls, loot, xp.
2. Data stays in `configs/*.toml`; tests read numbers from the registry.
3. **New: the skill-check rule.** Real-time play happens in the client. The server rolls what is ON the line (the fish, the ore, the
   enemy) when the action starts, the client plays it, and sends back what the player did as plain numbers (a timing quality 0..1, hits
   landed, a path). The server clamps them and decides the result. One rule for every minigame, so no minigame can mint loot.
4. **New: timing is now allowed to matter.** The "bonus, never a penalty" rule protected Discord players; with the bot no longer a place
   to skill, good play may pay properly (and bad play may cost, where that is fun: a snapped line, a cave-in).
5. **New: AFK lives in the services, both front-ends show it.** Auto-miner, pet sidekicks, crops, shipments: the app shows them in the
   world, the bot shows them as a status page with Collect/Start buttons.

## Look and feel (the design system, built first)
- **Fonts** (bundled, offline): a chunky display font for titles and numbers (proposal: *Pixelify Sans* or *Lilita One*) and a very
  readable body font (proposal: *Nunito*). Owner picks from a type sheet.
- **Theme tokens** in one file (colours per area, rarity colours T1..T7, spacing, radii, shadows); every page uses them.
- **Big art:** items at 48-64 px in lists, 96-128 px in detail cards, pixel art scaled crisp (`image-rendering: pixelated`). Art is
  bundled from `art/` (export script), with Discord's CDN only as a fallback.
- **Motion:** one small animation kit (Web Animations API): pop-in, float-up numbers ("+12 Iron Ore"), shake, glow pulse for rare items,
  page slides, a loot fountain for rare drops. Canvas particles in scenes (dust, sparks, splashes, leaves).
- **Sound** (later, optional): a hit, a catch, a rare-drop sting. A mute key.
- **Keybinds everywhere:** one keymap module, shown on screen (key hints on buttons), rebindable in Settings. Global: `M` map,
  `I` inventory, `Esc` back, `Enter` confirm, `Tab` chat, `?` the key sheet. Each scene adds its own (shown in its corner).
- **Readable:** every number has a label, every icon a tooltip, one concept per page, a short "how to play" card the first time a
  scene opens (dismissable, reopen with `?`).

## The inventory, done right
A full page: a big grid of tiles (art at 56 px, quantity badge, rarity frame and glow for T5+), tabs by category with counts
(Ores, Fish, Wood, Crops, Parts, Tools, Scrolls, Pet food, Quest), search, sort (rarity, value, newest, name). Selecting a tile opens
a **detail card**: big art, name, tier, description and wiki text, sell price and where to sell, **where it drops** (from the drop
tables), what it is used in (recipes, upgrades, quests). Tools and parts show their traits and stats. A **Collection** tab (the
collection log we discussed): every item in the game as a silhouette until found, grouped by area, with set bonuses later. Keys:
arrows move the selection, `/` search, `1`-`9` tabs, `S` sell (with a confirm).

## The skills, rethought (proposals: the owner approves or changes each before its agent builds it)
Each skill keeps its data (items, locations, drop tables, tools, mastery) and gets a new way to PLAY. Every one is a canvas scene with
keys, readable hints, and the skill-check rule.

- **Mining: the Delve.** You see the shaft side-on and move a little miner through the rock in real time: `A`/`D` move, `S` digs down,
  `Space` swings (the strike bar: the meter STOPS where you pressed and shows how well you landed; better strikes break rock faster and
  add less pressure). Rock has hardness (hits to break); ore glints through the rock near your lantern; pressure still builds and the
  shaft creaks and drips dust as it climbs; braces are props you place; bombs blow a hole; checkpoints are ledges; the vault is the
  floor. Wyrmholes are a portal you can choose to jump into. Push-your-luck stays the heart of it.
  *Quick win first (in the slice): freeze the meter where you struck, show the landing (Perfect/Good/Miss) for a moment.*
- **Fishing: cast, bite, fight.** Hold `Space` to charge a cast (power = distance = which fish are in range), watch the bobber; a bite
  is a splash and a sound, react fast. The fight is a tension bar: hold `Space` to reel, release when the line strains; the fish's
  behaviour comes from its data (darters, sulkers, runners). The existing **tells** and **boss twists** come back as fight moves
  (a Mirror boss flips your keys, Fog hides the bar). Snapped lines lose the fish. Radar, books, quests and records stay.
- **Foraging: read the grain, chop to the rhythm.** A tree in front of you shows its grain; each grain wants a chop (`W` overhead,
  `A`/`D` side cuts, `S` undercut: the existing grain/style data). Chops land on a beat; a combo meter grows on good hits; the tree
  cracks and falls with a satisfying crash (leaves, wood chips). **Community and party trees become live**: you see other players'
  chops land on the same tree in real time over the websocket.
- **Farming: your plot, alive.** A small top-down farm you move around (arrows), till, plant, water (the can is a short timing pour:
  too little or too much matters), harvest with a sweep. Rain, blessings and anomalies are visible weather. It keeps growing while you
  are away (the bot reports it and can harvest/replant). The Farmer's Market is a stall with a quick haggle (a timing/guess minigame).
- **Combat: turn-based with action commands.** Keep the turn engine and classes, add timing: press on the beat as your attack lands for
  bonus damage, press as the enemy swings to block or parry. Each class has a different feel (Melee charges, Archer aims a reticle,
  Wizard traces a rune, Tank parries). Enemy kinds from the game review make classes matter. Dungeons become a small map you walk.
- **Smithing / Forge:** a hammer-on-the-anvil timing game for quality (heat bar + strike), imbuing as a pour.
- **Pets:** they follow you in scenes, help a little visibly, do their AFK jobs (the bot shows those too).
- **Casino and minigames:** kept, reskinned later (low priority).

## World, discovery and story
- **The Map** is the hub: islands appear as you discover them (sail with the ship; ship tiers gate distance, as now).
- **Every area has several skills at a range** (soft to hard spots), so a newer player and a veteran can be in the same place doing
  different things. Walls stay at the hardest spots and bosses (see the integrated-design discussion, 2026-11-24).
- **Discovery:** a skill is unknown until you find it: a teacher NPC on an island (portrait, dialogue, a short first lesson), a
  wreck with a fishing rod, a strange glowing tree. The Skills page fills in as you go.
- **Story:** the 7-area story from `game-review.md` phase 1 (already on a worktree branch) becomes chapters with dialogue scenes
  (portrait, text box, Continue on `Space`). The owner writes the story in `configs/quests.toml`; the app plays it.
- **Presence:** each area shows who else is there and what they are doing; area events (an invasion, a giant tree) everyone joins.

## The Mac app
- **Tauri v2** wraps `app/` into `Coconut Capitalist.app` (small, native window, real menu, auto-updates later). Needs Rust
  (`rustup`, one install) and the Xcode command line tools (already installed).
- **For testing:** the app talks to a game server. On the owner's Mac, one script starts the server on `data/dev.db` and opens the
  app. For friends: the server is hosted (a small VPS, `docs/HOSTING.md`) and the app points at it.
- Unsigned test builds open with right-click → Open the first time. Signing/notarising (Apple developer account) only when it is shared
  widely.
- **Windows** builds with the same Tauri project, but must be compiled ON Windows (a Windows PC, or a free GitHub Actions Windows
  runner later). Mac cannot build the Windows app itself.
- **Browser:** `npm run build` makes a static site (`app/dist`) that any web host serves; the server's `API_CORS_ORIGINS` lists that
  host. Same keys, same scenes. Browser limits that do not bite this game: no file system (not needed), and the tab must be focused for
  keys (normal).

## Build order
**Phase 0, foundation (one lead session, serial, first: everything else builds on it).**
1. Create the `app` branch and the `../coconut-capitalist-next` worktree; move the client into `app/`; `data/dev.db` from a copy of the save.
2. Tauri: a Mac `.app` that opens the client; a `./play` script that starts the server + app.
3. Design system: fonts, tokens, motion kit, keymap module + key sheet, big-art `Icon`, art export into `app/public/art`.
4. App shell: the Map hub, page transitions, top bar (wallet, level, area), chat drawer (`Tab`), settings (keys, volume, server URL).
5. Quick wins on the current mine: frozen strike meter with Perfect/Good/Miss, bigger art. The inventory page + detail card.
6. Phaser set up for scenes, with one shared "scene frame" (keys corner, how-to card, pause on `Esc`).

**Phase 0: what was built (2026-11-25).** Where things are, for every later agent:
- `./play` (repo root): game server on `data/dev.db` (port 8766) + the Mac app in dev mode (5175); `./play browser`; run again to
  restart; `./play stop`. Client edits are live. `npm --prefix app run mac` builds the debug `.app`.
- `app/src-tauri/`: Tauri v2 (window 1280x820, min 960x640). Server URL is a setting (`app/src/settings.ts`), editable on Settings
  and the log-in page. CORS allows the Tauri origins (`cococap/api/app.py`).
- Design system: `app/src/theme/tokens.css` (all colours incl. rarity T1-T7 and area tints, spacing, radii, shadows, motion),
  `theme/fonts.ts` (4 bundled pairings; default Lilita One + Nunito; type sheet at Settings > Type sheet or `#/type-sheet`),
  `ui/motion.ts` (popIn, floatUp, shake, glowPulse, slideIn; all no-ops on Low effects), `ui/keys.tsx` (THE keymap: `useKeys`
  layers, dialogs > pages/scenes > global; `Key`/`KeyButton` caps; `?` sheet), `ui/Icon.tsx` (big art: bundled first, CDN/emoji
  fallback). Art: `app/scripts/export-art.mjs` copies `art/out` to `app/public/art` + `src/art-manifest.json` (committed); item JSON
  has `art` (names, best first).
- Shell: `App.tsx` (hash router `router.ts`, page slides), `TopBar.tsx`, `pages/Map.tsx` (home), `Feed.tsx` (chat drawer, Tab),
  `pages/Settings.tsx`. Skills the app can play are listed in `app/src/skills.ts` (`page`).
- Inventory: `pages/Inventory.tsx` + `pages/ItemCard.tsx`; server `GET /items/{id}`, `POST /items/{id}/sell`
  (`cococap/api/items.py`), sources/uses from `cococap/services/item_info.py`. Tests: `tests/test_api_items.py`, `test_api_player.py`.
- Mine: `pages/Mine.tsx` + `pages/StrikeBar.tsx` (meter freezes 0.6 s with Perfect/Good/Miss).
- Scenes: `scenes/SceneFrame.tsx` (keys corner, how-to card once then `?`, pause on Esc, `useScene()` for paused/lowEffects),
  `scenes/PhaserView.tsx` (Phaser 4 WebGL, lazy chunk, `bridge` object page->scene), `scenes/mine/MineBackdrop.ts` (lantern shader).
  Phaser 4 shaders: `this.add.shader({name, fragmentSource, setupUniforms}, x, y, w, h)`; see
  `app/node_modules/phaser/docs/Phaser 4 Shader Guide`.
- Not done from Phase 0: rebindable keys (Settings), inventory "newest" sort (needs acquisition times), Collection tab, sound,
  loot fountain. The Mac app is unsigned (right-click > Open the first time).

**Phase 1, the skills (parallel agents, one per skill; see "Agents").** Each: a one-page design note (owner approves) → service changes
+ tests → API → scene → play-test in the browser pane → owner review. Order of value: fishing (a new player's first skill), mining Delve,
foraging, combat, farming, smithing.

**Phase 2, the world.** Map with discovery, area presence and events, NPC dialogue, story chapters, skill discovery, collection log.

**Phase 3, ship it to friends.** Hosting, the Discord companion (progress + AFK pages, notifications, `/applink`), trim the bot's
skill screens, merge `app` into `master`, Mac builds for friends, then Windows.

## Agents (how to go fast without agents breaking each other)
- **Phase 0 is one session.** It sets the patterns every agent copies (scene frame, API shape, design system). Parallel agents before
  that would each invent their own.
- **Phase 1 runs 3-5 agents at once**, each in **its own worktree on a short branch off `app`** (`app-fishing`, `app-mining`, ...),
  merged into `app` by the lead after review and tests. Short-lived branches need the owner's OK (CLAUDE.md allows 3 branches).
- **Ownership so they never collide:** each skill agent owns `cococap/services/<skill>*.py`, `configs/<skill>.toml`,
  `cococap/api/<skill>.py`, `app/src/scenes/<skill>/`, `tests/test_<skill>*.py`. Shared files (`configs/items.toml`,
  `cococap/registry/models.py`, `cococap/api/views.py`, `app/src/App.tsx`, the design system) get small appends only and land fast; the
  lead resolves conflicts at merge.
- **Every agent's brief** names its files, the skill-check rule, the design note it builds from, the tests to run, and "play it in the
  browser pane and attach screenshots" as the definition of done.

## Decisions for the owner (answered 2026-11-25: yes to all five)
1. **Workspace:** `app` branch in `../coconut-capitalist-next` (recommended), or a brand new repo, or rough work on `master`?
2. **Agent branches:** OK to create short-lived `app-<skill>` branches for parallel agents (deleted after merge)?
3. **Skill order and concepts:** fishing → mining → foraging → combat → farming → smithing, with the concepts above? Change any.
4. **Fonts:** pick from a type sheet (Phase 0 makes one), or name a style ("cozy pixel", "chunky cartoon", "clean modern").
5. **Rust install:** OK to install Rust with `rustup` for the Mac app?
