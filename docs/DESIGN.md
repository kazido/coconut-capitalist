# Design: the systems that stay

Coconut Capitalist is being rebuilt as an app (`docs/plans/app-first.md`). The way each skill is PLAYED is being redesigned one scene at a
time, so this file only describes the systems underneath that stay: what exists, where its rules and numbers live, and the few rules
that hold everywhere. Numbers live in `configs/*.toml` (read them there, they change); rules in `cococap/services/`. The long Discord-era
design log (2025-2026) is in git history: `git show master:docs/DESIGN.md`.

## Rules that hold everywhere
- **Rules in services, data in configs, the app only draws.** Services never import the API or the client. Tests read numbers from the
  registry (`get_registry()`), never hard-code a configured value.
- **The skill-check rule.** Real-time play happens in the app. When an action starts, the server rolls what is on the line (the fish, the
  ore, the enemy); the app plays it and reports plain numbers (timing 0..1, hits, steers); the server clamps them and decides. No client
  number may mint loot. Example: `services/fishing_fight.py`.
- **Timing may matter.** Good play may pay properly and bad play may cost, where that is fun (a snapped line, a cave-in).
- **Atomic payouts.** Anything that pays or spends does it in one transaction or not at all, and pays once (double clicks get nothing).
- **Player-facing errors** are `GameRuleError`s (`cococap/errors.py`): the API answers 400 with the message. Anything else is a bug.
- **Where an effect belongs.** Mastery = how YOU play (skill-wide, respeccable). Enchant = what a scroll adds to ONE tool. Tool ability /
  fork = what the tool IS. Pet = a passive while active. Pick one home per effect.

## Player and economy
- **The player** is `cococap/user.py` `User`: bits, tokens, luckbucks, items, tool instances, skills, settings, stats. Every service takes one.
  Stored with SQLAlchemy (`cococap/db/`), migrations in `migrations/versions/` (Alembic).
- **Currencies** (`configs/economy.toml`): **bits** = power (tools, seeds, upgrades; earned by selling and play), **tokens** = progress (they
  buy ranks, `configs/ranks.toml`; 1 a day plus a chance each active hour), **luckbucks** = fun only (cosmetics; never power).
- **Selling** (`services/shop.py`): everything but tools sells; the area you are in decides the shop and its `sell_bonus`.
- **Levels and xp** (`services/levels.py`, `configs/levels.toml`): one quadratic curve for every skill; level rewards and milestones in the config.
- **Income guards** (`tests/test_economy_guard.py`, `python -m scripts.balance`): no skill out-earns another by much at starter gear; a
  failing guard means a payout changed without looking at the others.

## World
- **Areas and locations** (`configs/areas.toml`, `configs/locations.toml`, `services/areas.py`): 7 areas reached by the ship; each skill has
  14 named locations (mines, waters, forests, fields), opened by area (gates) and level.
- **Quests** (`configs/quests.toml`, `services/quests.py`): a story and side quests per area; goals read counters the game already keeps;
  rewards scale with play time. Quest items have no rarity.
- **Bestiary** (`services/bestiary.py`) and **wiki** (`services/wiki.py`): written from the registry, so they never go out of date.
- **News** (`services/news.py`, `configs/notices.toml`, `configs/changelog.toml`): notices shown once per player, and the changelog.

- **The world grid** (`services/world.py`, `world_gen.py`, `configs/world.toml`, `configs/maps/*.json`, `api/world.py`, `api/stations.py`,
  `app/src/pages/World.tsx`): each island is a top-down tile grid you walk, a hand-made hub (drawn in the dev Map Editor) plus generated
  wilds (kept for dungeons). The island is the app's home screen; other pages open over it. Click to walk (tile paths, a steady glide); click a node to work it (a slow
  auto-swing, keys much faster): trees mash Space across wearing spots (A/D), rocks a timing bar, fishing a cast, the bite and a
  short reel combo. Crits are luck. The server caps hits per second and clamps every reported number. Skills are done on tiles:
  trees and bushes take hits (real foraging Trees), water takes a quick cast (a tap on the bite, no fight), the quarry is a mine run broken
  a tile at a time (pressure, collapse, the minecart banks), the farm sign, workbench and anvil open panels. Glowing tiles are rare events (a swirl opens the fishing fight). The client walks; every action is checked by the
  server. Plan and decisions: `docs/plans/app-world.md`.

## Skills (the play is being redesigned; the data stays)
- **Mining** (`services/mining.py`, `configs/mining.toml`): a push-your-luck descent; rock hardness, pressure, braces, bombs, checkpoints, the
  vault, mine types, wyrmholes, the reactor and magnet. In the world it is the cave (`MineRun.break_tile`); the old Mine page stays until caves are OK'd.
- **Fishing** (`services/fishing.py`, `fishing_fight.py`, `fishing_community.py`, `configs/fishing.toml`): 14 waters with their own fish
  tables, record sizes, daily/weekly quests, books, the radar, crab pots, Double Hook. The app's cast/bite/fight: `docs/plans/app-fishing.md`.
- **Foraging** (`services/foraging.py`, `party_tree.py`, `releaf.py`, `configs/foraging.toml`): trees with species and grains, spots that wear,
  wedges, community and party trees, the Releaf Foundation.
- **Farming** (`services/farming.py`, `market.py`, `configs/farming.toml`, `configs/market.toml`): plots that grow on the clock, zones,
  watering, the Farmer's Market.
- **Combat** is PAUSED (`services/combat.py`, `dungeon.py`, `party_boss.py`, `configs/combat.toml`, `enemies.toml`, `dungeons.toml`,
  `drops.toml`): class by weapon kind, zones, dungeons. Confirm with the owner before touching it.
- **Minigames and the casino were cut** (2026-11-25); they will be redesigned.

## Items, tools and crafting
- **Items** (`configs/items.toml`, `cococap/registry/models.py` `Item`): id prefixed by category (`fish_cod`, `material_iron_ore`), rarity
  1-7, sell price, optional drop table. Every item needs art or an emoji. Use the `add-item` / `remove-item` skills.
- **Drops** (`services/loot.py`, `services/odds.py`): 1-in-N tables rolled rarest first; `odds` works out the real chance for display.
  **Stars** (`services/stars.py`): gathered materials can come starred; deeper locations give better stars.
- **Tools** (`configs/tools.toml`, `services/equipment.py`, `tool_effects.py`): one per skill, unique instances, every tool starts at power 3;
  power does several things per skill. Forks: from tier 3 a tool splits into roads with their own ability.
- **Smithing** (`services/smithing.py`, `configs/smithing.toml`): tools and weapons are built from dropped parts (tier x quality x traits);
  salvage; the Smithing light skill. **Forge and imbuing** (`services/forge.py`, `configs/forge.toml`): element spirits and nits.
  **Named weapons** (`services/named_weapons.py`, `configs/named_weapons.toml`). **Accessories** (`services/accessories.py`).
- **Enchants and scrolls** (`configs/enchants.toml`, `configs/scrolls.toml`, `services/enchanting.py`, `services/scrolls.py`): a scroll adds
  one level of an enchant to a fitting tool; three per skill plus three global, about one every few hours of play.
- **Mastery** (`configs/mastery.toml`, `services/mastery.py`, editable sheet `docs/mastery-trees.md`): a point every 5 skill levels, branches
  of nodes per skill, level-50 capstones tuned to be equally strong.
- **Crafting** (`configs/recipes.toml`, `services/crafting.py`): the Workbench; bits and items are taken together or not at all.

## Pets, shipments and other players
- **Pets** (`configs/pets.toml`, `pet_score.toml`, `services/pets.py`, `pet_score.py`): found in the wild while you play; duplicates add stars;
  food levels them; the active pet gives a bonus; sidekick loadouts.
- **Shipments** (`configs/shipments.toml`, `services/shipments.py`): per-skill crates to fill for rewards (basic at level 10, hard at 30).
- **Parties** (`services/party.py`, `party_invites.py`): bonus xp for every member; party trees and party bosses build on them.
  **Trading** (`services/trade.py`): both players accept, all or nothing.
- **App accounts** (`services/app_accounts.py`): a username and password tied to a save. Sign-up still uses a one-time code for a save id
  (`python -m cococap.api code <id>`), from when saves came from Discord.
