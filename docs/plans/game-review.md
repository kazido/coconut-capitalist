Status: APPROVED as the direction (2026-11-23). Each build-order phase gets its own plan before code; open questions at the end.

# Whole-game design review (owner asked 2026-11-23)

## Context
The owner wants big difficulty walls instead of linear "each enemy slightly better" progression, armor, a quality fix (Appraiser),
a Map split (Map / Shops / Quests) and a story through all 7 areas. While designing, the gear stack showed real bloat: tools, weapons,
accessories and (new) armor each follow different rules, and there is no reason to pick one combat class over another.
The owner chose: **review the whole game first, then plan everything from it**, leaning **lean and coherent**.
Already decided: 3 walls (entering Rust Belt, Aerial Glades, The Void); every part (tools too) gets quality; restricted parts are cut;
weapons give attack only (armor gives the defensive stats); the story runs through all 7 areas.
Owner's objection to armor sharing weapon parts (kept): you would have to give up a new weapon to build armor, so nobody explores weapons.

Each "Build order" phase below gets its own short plan before any code.

---

## 1. The core loop, as it is now
Travel to an area -> level skills there (mining, fishing, foraging, farming, combat) -> earn bits, materials, parts -> upgrade the ship
(bits + materials + ONE skill at a level floor) -> sail to the next area. Smithing turns parts into tools/weapons. Side systems:
pets, mastery trees, shipments, trading, parties, casino/minigames, Releaf, dungeons, community, ranks.

**What works:** five skills with their own minigames; the map of areas with themed spots; crafting your own gear from found parts;
dialogue NPCs; level-up rewards; data-driven configs.

**The four real problems**
1. **Progression is linear and soft.** Enemies have flat stats that rise smoothly (attack 12 -> 75 over 7 areas); a weapon's tier power is
   `1,2,3,5,7,10,14,20`; nothing in an area checks that you are ready. You never hit a wall, so nothing feels earned.
2. **Gear rules differ per item.** Tool = 3 parts + trait picking + quality roll + enchant + restricted flag. Weapon = 2 parts + picking + roll
   + element + nits. Accessory = no parts, 1 trait, main slot x2. Each new item invents its own rules.
3. **Classes have no reason to differ.** Every zone is "a few foes with hp and attack". Nothing rewards a tank, an archer or a mage,
   so the best class is just the one with the most damage.
4. **The gathering skills do not feed combat (and vice versa).** A miner's ores never make you stronger in a fight; a fighter's drops
   do not help the farm. The game is five side-by-side games sharing a wallet.

## 2. The identity (the one sentence every system must serve)
> **You find things, you make your own gear from them, and that gear breaks the next wall.**

Three pillars, and a test for every feature ("does it make finding or making more exciting, or is it just another rule?"):
- **Find**: drops are exciting because of tier (band), quality and traits.
- **Make**: everything you wear is crafted by you, with ONE crafting rule.
- **Break the wall**: each band of areas is comfortable to farm, the next is a struggle, and the rewards jump.

## 3. One gear rule
**Every crafted piece = parts. Every part = tier x quality x traits. Nothing else.**
- **Tier** = the band (how strong). **Quality** (Crude / Fine / Superb / Masterwork) is rolled ON THE PART when it drops: the smithing
  roll goes away; a finished piece's quality is the average of its parts (shown as a grade), its power is the sum of part tier x quality.
- **Traits** (proposal, owner was unsure): no picking. A part keeps every trait it rolled; fewer, stronger traits (1 at T1-T2, 2 at T3-T6,
  3 at T7-T8). Builds come from which parts you combine. Cuts the hardest rule in the game (rolled vs kept tables).
- **Enchants** stay the one "ability" slot on tools. **Elements** stay the one combat-only extra (and become a real stat boost, see 5).
- **Restricted parts: cut** (existing tools keep a second enchant they already have; no new ones roll).
- **Accessories** stay the one partless layer (simple: tier + 1 trait, main slot x2). Fine as long as they stay small.

## 4. Walls and bands
| Band | Areas | Part tiers | Enemies |
|---|---|---|---|
| 1 | Slime Hill, Twilight Desert | T1-T2 | gentle |
| **Wall 1** | Rust Belt, Cadrega City | T3-T4 | x3 on entry, then ~x1.25 per area |
| **Wall 2** | Aerial Glades, Star Kingdom | T5-T6 | x3 on entry |
| **Wall 3** | The Void | T7-T8 | x3 on entry |
- **Weapons and armor** get their own banded power table (example per part, Crude -> Masterwork: band 1 8-21, band 2 24-60, band 3 72-180,
  band 4 216-540): a Masterwork part reaches the next tier, the next band always wins. **Tools keep today's gentle table** (skill pay
  is guarded by `tests/test_economy_guard.py`), they only gain quality.
- **Wall areas pay much more**: enemy xp, bits and part tiers jump with the enemies. Enemy stats get a per-zone multiplier in config
  instead of hand-tuning 40 enemies.
- **The ship ALSO checks combat readiness** at each wall (a combat level floor in addition to "any one skill"), so the wall is real.

## 5. Combat: armor, classes, elements
**Armor = crafted from GATHERING materials, not parts** (keeps weapon parts for weapons: the owner's objection).
- One armor slot. Crafted at the Forge from an area's materials: the **band** picks the tier, the **stars** of the materials (1-3, already
  dropped by every gathering skill, with almost no use today) pick the quality. Focus by material family: **Plate** (ores: defense),
  **Hide** (fish and forest: hp), **Weave** (crops and fibres: speed).
- This is what finally ties the skills together: **to break a wall you must level the gathering skills of that area for its armor**
  ("work hard on your skills before moving on"), and fighters need miners/farmers (trading, parties).
- Armor carries the defensive stats; weapons give attack (bows a little speed; shields keep some defense as the tank's weapon).

**Classes get a reason to exist: enemies with jobs.** Each wall area mixes enemy kinds that favour a class:
- **Armored** (high defense, shields): tank/melee armor-break skills and Earth pierce shine.
- **Swarms** (many weak foes, max_foes 4-5): wizard AOE shines.
- **Evasive / fast** (high speed, hits first): archer crits and speed shine.
- **Heavy hitters / bosses** (telegraphs): tank taunt/brace and Light healing shine.
A player can win anywhere with any class, but each zone is noticeably easier with one; dungeons and party bosses ask for a mix. Class xp is
per class, so trying a second class is a real (but optional) investment. The Class page says which enemy kinds each class beats.

**Elements as power:** each imbued part also adds a flat % of weapon attack (proposal: +20% each, +50% for a Resonance) on top of its rider,
so the wizard brothers are a big, felt upgrade. Enemies get light element weaknesses later (open).

**Appraiser** (proposal: Cadrega City, the first city after wall 1): rerolls ONE part's quality on a finished piece; never goes down; costs
bits + a material, more for higher tiers. Armor's quality (from stars) is rerolled the same way.

## 6. Guidance: Map split and the story
- **Map page**: the picture, travel (sail), the ship, and this area's skill spots. **Shops page**: every shop and NPC here (area shop,
  Travelling Merchant, Black Market, Forge, wizards, later the Appraiser). **Quests page**: this area's story steps + 2-3 side quests.
  (Today all of that is one page, `cococap/screens/map.py`.)
- **Main story, all 7 areas**, one concept per area, rewards that point at the next step. Draft:
  1. **Slime Hill** - "Washed ashore": catch 5 fish (fishing), reach fishing 5, win 3 fights in the Graveyard (combat), patch the raft.
  2. **Twilight Desert** - "The trader's favour": sell to the shop, buy a T1 part, meet the Dune Wizard and imbue a core (elements).
  3. **Rust Belt (wall 1)** - "Heat of the forge": mine ore, smith your first tool, forge a specialty weapon, craft Plate armor, beat the Scrap Titan.
  4. **Cadrega City** - "Big city prices": plant and harvest (farming), visit the Appraiser, finish a shipment, trade with a player or the market.
  5. **Aerial Glades (wall 2)** - "Above the clouds": fell trees (foraging), meet the Glade Wizard (second element: a Resonance), clear a dungeon.
  6. **Star Kingdom** - "The royal commission": a starred-material armor set, a party boss, a mastery node.
  7. **The Void (wall 3)** - "What the void took": the Hollow King, the end of the story (and a teaser for what is next).
  Each step is data (`configs/quests.toml`: id, area, kind of goal read from existing stats, count, reward, dialogue line), progress read
  from existing counters (`user.get_stat`, skill stats), so most steps need no new tracking.

## 7. Cut, merge, keep (the bloat list)
- **Cut:** restricted parts; trait picking (proposal); the quality roll at smithing; stat-only weapon hp.
- **Merge:** stars become armor quality (gives an existing system a job); the Appraiser is the single "fix my roll" sink.
- **Keep, unchanged:** the 12 weapon types (identity from skills), nits, elements, accessories (small), enchants, pets, mastery.
- **Watch (not this review):** casino/minigames, Releaf, community trees, shipments: fine, but each is a separate "game" to keep balanced.

## 8. Build order (each its own plan, in this order)
1. **Map split + Quests system + the 7-area story** (independent of gear; teaches the game; uses existing counters). **BUILT (phase 1, on the design worktree branch):** Map/Shops/Quests tabs, `configs/quests.toml` (51 draft quests), `services/quests.py`; see DESIGN.md "Quests". Later phases add their own quest steps (armor, the Appraiser).
2. **Part quality + no trait picking + cut restricted** (one gear rule; migration gives existing parts a quality from their tool's grade).
3. **Bands and walls**: weapon power table, enemy per-zone multipliers, wall rewards, ship combat floors; a combat sim row per band in
   `scripts/balance.py` and a guard test (a band-N player wins band N, struggles in band N+1).
4. **Armor from starred materials** (Forge recipes, focus, slot) and weapons -> attack only.
5. **Enemy kinds and class identity** (armored / swarm / evasive / heavy mixes per wall area; Class page text).
6. **Elements as stat boost + the Appraiser.**

## Open questions for the owner
- Trait rule: no picking with fewer, stronger traits (proposal) or keep picking?
- Armor from gathering materials + stars: does that feel right as the bridge between skills and combat?
- Ship combat floors at the walls: OK that a non-fighter must do some combat to pass a wall (or should armor/skill levels count too)?
- Appraiser location (Cadrega City?) and the story draft: which steps to change.
