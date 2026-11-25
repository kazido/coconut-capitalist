# Status: what is true now

Short on purpose. Rules: when work merges, remove its line here and delete its plan; never keep a changelog (use `git log`). How systems work: `docs/DESIGN.md`.
Setup and moving machines: `docs/DEVELOPING.md`. Working rules: `CLAUDE.md`. Last pruned 2026-11-18.

## Built and live in the code
Skills: mining (14 mines, descent, wyrmholes, reactor, magnet with auto-aim), fishing (14 waters, radar, quests, books, bosses), foraging (14 forests, community
and party trees, Releaf Foundation), farming (14 zones picked on the Farm page, per-zone byproduct materials, market twice a day). Pets (25 flame wisps), mastery trees, shipments by skill,
trading, parties, casino and minigames, crafting, ranks, wiki, per-skill stats pages, areas and the ship (the Map page is the main menu into the world), the channel janitor (ops).
Screens are consolidated into tab pages (33 registered). Item ids are prefixed (`<category>_<name>`), emoji named by id. Combat is live again (classes by weapon, 14 zones, tiered party dungeons; DESIGN.md "Combat").

## Plans still open (`docs/plans/`)
- `game-review.md`: APPROVED direction (2026-11-23). One gear rule (parts = tier x quality x traits), 3 walls (Rust Belt, Aerial Glades, The Void), armor from starred gathering materials, enemy kinds for class identity, Map/Shops/Quests split + a 7-area story. Build order inside; phase 1 (Map split + quests + 7-area story) is BUILT on a worktree branch, not merged (open: owner edits the story/companion in `configs/quests.toml`, balance of rewards, `ui_quest`/`ui_map` icons and a companion portrait); next: phase 2 (part quality).
- `tools-smithing.md`: APPROVED. Tools are 2 dropped parts (base + trim; the accent part was cut, tools x tool_power_scale), Smithing light skill, salvage, accessories, notices/changelog first.
- `map-world.md`: APPROVED, phases 1-4 built (Map page, gates, spots per area, area shops + tier parts, part shops on the map, NPC lines, 28 spots renamed + migration 0016). Open: phase 5 ideas, balance pass, combat zone enemies for moved zones. ART TODO: re-upload the 28 renamed `location_*` emoji and a `ui_map` icon.
- `levelup-rewards.md`: BUILT. Every level gives bits + a small skill stat, milestones give food/parts/bits, and a Level up! screen lists rewards, mastery points and unlocks. Open: balance pass, level 100, smithing.
- `weapon-types.md`: phase 1 BUILT on a worktree branch (12 weapon types, per-type skill pools unlocked by weapon tier, smithing class menu), not merged. Next: art, balance, elements, chase weapons.
- `weapon-parts.md`: BUILT on master (core + binding weapon parts, weapon traits in combat, shared tier table, 11 tool traits, no cap). Next: weapon part shops, balance of trait amounts and drop rates.
- `forge-imbuing.md`: BUILT on a worktree branch, not merged (steps 1-5: element spirits, nits, the Forge, imbuing wizards, element riders/Resonances/pairs in combat). Open: owner names for the wizards, balance pass (nit amounts and costs, fees, proc chances), DESIGN.md section, deleting the plan after the merge. ART TODO: nit emoji, 6 element emoji, 3 pair emoji, Forge icon, 2 wizard portraits.
- `foraging-materials-needed.md`: foraging has too few materials; needs designer input.
- `starred-materials.md`: drops wired in all 4 skills; open: zone->forest text rename, late upgrade costs, UI check.
- `pet-score-1000.md`: pet score out of 1000 + traits + Mythical/Celestial pets. Direction approved, not built.
- `pet-sidekicks.md`: APPROVED, built on master: loadouts, score, tank, Collect/Fuel UI, food buff, foods, guard test. Open: Mythical + Celestial pets and their traits, lend-tool screen (on hold) + equipped check, haul drop tables, balance pass, pet-food art.
- Combat follow-ups: icons for the 6 zone emoji (🪦🏛️🏭🌥️⛈️☄️) and the dungeon map glyphs (art, fixes `test_glyphs`); party-size boss scaling and dungeon run xp; refresh the combat rows in `scripts/balance.py`.
- `notes-2026-11-18.md`: bigger ideas (fuels, recipe rebalance, tutorial/lore, screen streamlining).
- `standalone-app.md`: APPROVED. Playable slice BUILT: `cococap/api/` (FastAPI in the bot's process when `API_ENABLED=1`, or `python -m cococap.api` alone), accounts + `/applink`, mining with a strike bar, inventory, live chat/drop feed; client in `../coconut-capitalist-app`. Next: packaging + hosting, fishing, Map/ship in the app.
- `app-first.md`: PROPOSED (2026-11-25). The app becomes the main game (Mac first, every skill rebuilt as a real-time scene, world/discovery/story); the bot becomes a companion (progress + AFK). Recommends an `app` branch in `../coconut-capitalist-next`. Waiting on the owner's 5 decisions.

- `area-mechanics.md`: BUILT: skill mechanics (radar, reactor, magnet, pots, quests, books, market, Releaf, party tree, pet house, hard shipments) open by area, plus the Pet Dealer in Star Kingdom. Open: dealer prices, balance, art.

- App dev tools: `./play` runs with `APP_DEV=1`, so the log-in page has a Dev account button (save `devplayer`, id 900000000000000001) and a Dev page (`cococap/api/dev.py`, `app/src/pages/Dev.tsx`): bits/tokens/luckbucks, any item, tools, skill levels, jump to any area, reset cooldowns, empty bag. Cheats refuse every save but the dev one.

## Known open items
- Balance is guesses (`TODO(balance)`): mining locations, axe/can road stats, shipment sizes, radar costs, fishing/foraging/farming capstones, Forest 14 unlock,
  waters 5-14 reuse placeholder fish.
- Old-player migration from Mongo waits on a working login (`scripts/import_mongo.py`). Hosting (VPS, backups, deploy) is unbuilt: `docs/HOSTING.md`.
- ART TODO (waiting on the new art pipeline): pet foods still use unicode emoji (`food_harvest_mash`, `food_garden_stew`, `food_golden_ear`, `food_pet_biscuit`, and the older `food_*` ones); each needs real art named by its id.
- ART TODO (pets): new Mythical pets and 1 Celestial pet (see `plans/pet-score-1000.md`), and all pets drawn with the rarity border and a dark outline.
- ART TODO: the 8 accessories (`acc_*`) all use a 💍 placeholder emoji; each needs framed item art named by its id.
- Emoji upload state may lag the art: check with `scripts/upload_emojis.py` (dry run) before assuming; restart the bot after uploading.
- Map tabs are buttons; places are listed by zone name; side quests are character stories (`after` chains, no fights); quest items (`category = "quest_item"`, one shared `ui_quest_item` emoji TODO art, teal colour, `find` rolls in `services/quests.py::roll_finds`): committed on master, art TODO `ui_quest_item`.
- Named weapon parts (16 named parts in all areas 1-7, 5 set weapons at the Forge, the Heat of the forge quest gives one): merged, balance TODO (odds and skills). DESIGN.md "Named weapon parts".
- Quest rewards by play time (`minutes` x `bits_per_minute` x `rate` per area, plus useful items per quest): built, balance TODO (minutes, rate, item counts). DESIGN.md "Quests".
- Not built yet: fishing minigame rework, party versions of each skill, channel drops (`exts/economy/drops.py` is old Mongo code).
