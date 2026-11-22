# Mastery trees (edit me)

Generated from `configs/mastery.toml`. Edit this file by hand, then ask Claude to read it and apply it to the config and tests.

## How it works today
- You earn 1 mastery point every **5** skill levels (level 100 = 20 points). Respec costs **100,000** bits.
- Each skill has several **branches** (different ways to play). A branch is a line of nodes: each needs the one before it, plus a skill level.
- A node has a **level** (skill level needed), a **cost** (points), and **effects** (a stat name and an amount; the stat names are the same ones tools and enchants use).
- The last node of a branch is a **CAPSTONE** that changes how you play.

## How to edit
- Change any cell. Add a row to add a node (keep rows in the order the player buys them). Delete a row to remove one. Add a whole `### Branch` block for a new branch, or a `## Skill` block for a new skill.
- Node ids are stable names for the code (lowercase_with_underscores). For a new node, invent an id; for an existing one leave it alone unless you want it renamed.
- **Effects**: `stat amount`, comma separated. Percent stats are fractions (0.25 = +25%). If you want a new KIND of effect, just describe it in the Description and write `NEW` in Effects: I'll build it.
- Keep the Description in step with the numbers (players read it). Change the Description wording freely.
- Anything in the **Notes** line under a table is yours: write ideas or questions there.

## Mining

### ⚙️ Reactor Engineer (`reactor`, 10 points)

_Make the reactor work for you: it cools the tunnels, mines while you are away, feeds the magnet, and holds the mine up when it would fall._

| # | Node id | Name | Level | Cost | Effects | Description |
|---|---|---|---|---|---|---|
| 1 | `coolant_loop` | Coolant Loop | 5 | 1 | reactor_cool 0.004 | Every reactor level cools the tunnel a little more: +0.4% less pressure per level. |
| 2 | `overclock` | Overclock | 10 | 1 | auto_speed 0.25 | The auto-miner digs 25% more lodes. |
| 3 | `efficient_magnet` | Efficient Magnet | 20 | 2 | magnet_save 0.3, braces 1 | The magnet burns 30% less meter per row, and you start every dig with one more brace. |
| 4 | `deep_reserve` | Deep Reserve | 35 | 2 | auto_hours 24, auto_speed 0.25 | The auto-miner stores 24 more hours of lodes and digs another 25% more. |
| 5 | `lifeline` | Lifeline | 50 | 4 | lifeline 1 | CAPSTONE: when a dig would collapse the mine, the reactor holds it once. You lose a little of what you carry, the pressure drops and you keep digging. It recharges after a few mines. |

Notes:

### 💰 Greedy Digger (`greedy`, 10 points)

_More ore from every lode, at the price of a creakier tunnel._

| # | Node id | Name | Level | Cost | Effects | Description |
|---|---|---|---|---|---|---|
| 1 | `pay_dirt` | Pay Dirt | 5 | 1 | ore_yield 0.1, danger_reduction -0.03 | +10% ore, but 3% more creaking. |
| 2 | `rich_veins` | Rich Veins | 10 | 1 | rich_chance 0.04 | +4% chance of a rich lode in every cell. |
| 3 | `motherlode` | Motherlode | 20 | 2 | ore_yield 0.2, danger_reduction -0.05 | +20% ore, but 5% more creaking. |
| 4 | `vein_sense` | Vein Sense | 35 | 2 | rich_chance 0.04, wyrmhole_chance 0.3 | +4% chance of a rich lode in every cell, and +30% wyrmholes. |
| 5 | `gold_rush` | Gold Rush | 50 | 4 | gold_rush 7 | CAPSTONE: every 7th cell you mine pays triple ore, with no extra creaking. |

Notes:

### 💎 Gem Hunter (`gem`, 10 points)

_The vault's gems and the odd cache: a long game of rare finds._

| # | Node id | Name | Level | Cost | Effects | Description |
|---|---|---|---|---|---|---|
| 1 | `gem_eye` | Gem Eye | 5 | 1 | vault_gem 0.5 | +50% chance of a reactor gem in the vault. |
| 2 | `wyrm_whisperer` | Wyrm Whisperer | 10 | 1 | wyrmhole_chance 0.5 | +50% chance that a lode is a wyrmhole. |
| 3 | `gem_sense` | Gem Sense | 20 | 2 | vault_gem 1 | +100% chance of a reactor gem in the vault. |
| 4 | `crystal_veins` | Crystal Veins | 35 | 2 | rich_chance 0.03, vault_gem 0.5, wyrmhole_chance 0.5 | +3% rich lodes, +50% vault gems and +50% wyrmholes. |
| 5 | `geode_cracker` | Geode Cracker | 50 | 4 | geode 0.0015 | CAPSTONE: about 1 cell in 670 is a geode with a reactor gem inside (one you have not placed yet). |

Notes:

_Mining has 3 branches, 30 points to buy everything; level 100 earns 20._

## Fishing

### 🎣 Angler (`angler`, 10 points)

_Fish bite sooner and your line holds: the steady, reliable catch._

| # | Node id | Name | Level | Cost | Effects | Description |
|---|---|---|---|---|---|---|
| 1 | `quick_bite` | Quick Bite | 5 | 1 | bite_speed 0.1 | Bites come 10% sooner. |
| 2 | `forgiving_line` | Forgiving Line | 10 | 1 | slips 1 | One more wrong arrow forgiven. |
| 3 | `double_hook` | Double Hook | 20 | 2 | double_hook 0.1, bite_speed 0.05 | 10% of the fish you land offer a free Quick cast, a second line already biting (a few seconds to take it; ignoring it costs nothing), and bites come 5% sooner. |
| 4 | `patient_hands` | Patient Hands | 35 | 2 | slips 1, bite_speed 0.05 | One more wrong arrow forgiven and 5% sooner bites. |
| 5 | `hot_streak` | Hot Streak | 50 | 4 | hot_streak 0.08 | CAPSTONE: every clean reel in a row makes your next catch pay 8% more (up to 5 in a row). A slip, or a fish that gets away, starts you over. |

Notes:

### 🪙 Treasure Hunter (`treasure`, 10 points)

_Chests and the odd rare find: fewer fish, bigger surprises._

| # | Node id | Name | Level | Cost | Effects | Description |
|---|---|---|---|---|---|---|
| 1 | `shiny_eye` | Shiny Eye | 5 | 1 | treasure_luck 0.25 | +25% chance that a hallucinated treasure is a chest. |
| 2 | `lucky_cast` | Lucky Cast | 10 | 1 | rare_luck 0.1 | +10% chance of the rare fish. |
| 3 | `chest_sense` | Chest Sense | 20 | 2 | treasure_luck 0.5 | +50% chest chance. |
| 4 | `rare_lure` | Rare Lure | 35 | 2 | rare_luck 0.2 | +20% chance of the rare fish. |
| 5 | `salvage` | Salvage | 50 | 4 | salvage 13 | CAPSTONE: every 13th fish you land also brings up a treasure haul (the chest loot table), no lock to pick. |

Notes:

### 🏆 Trophy Hunter (`trophy`, 10 points)

_Sea bosses and rare fish, at the price of slower bites._

| # | Node id | Name | Level | Cost | Effects | Description |
|---|---|---|---|---|---|---|
| 1 | `big_game` | Big Game | 5 | 1 | boss_luck 0.25, bite_speed -0.05 | +25% chance that a bite is a boss, but 5% slower bites. |
| 2 | `keen_eye` | Keen Eye | 10 | 1 | rare_luck 0.15 | +15% chance of the rare fish. |
| 3 | `boss_bait` | Boss Bait | 20 | 2 | boss_luck 0.5, bite_speed -0.08 | +50% boss chance, but 8% slower bites. |
| 4 | `trophy_hands` | Trophy Hands | 35 | 2 | slips 1 | One more wrong arrow forgiven (bosses are long). |
| 5 | `chum_slick` | Chum Slick | 50 | 4 | chum 1 | CAPSTONE: a boss you beat pays twice (bits and loot). |

Notes:

_Fishing has 3 branches, 30 points to buy everything; level 100 earns 20._

## Farming

### 🌱 Green Thumb (`green_thumb`, 10 points)

_Plots that tend themselves: seeds come back and a harvest can replant itself._

| # | Node id | Name | Level | Cost | Effects | Description |
|---|---|---|---|---|---|---|
| 1 | `seed_saver` | Seed Saver | 5 | 1 | seed_back 0.08 | +8% chance a harvest gives its seed back. |
| 2 | `rich_soil` | Rich Soil | 10 | 1 | crop_yield 0.06 | +6% bigger harvests. |
| 3 | `deep_roots` | Deep Roots | 20 | 2 | seed_back 0.12 | +12% chance a harvest gives its seed back. |
| 4 | `fertile_ground` | Fertile Ground | 35 | 2 | crop_yield 0.1, seed_back 0.05 | +10% bigger harvests and +5% seed chance. |
| 5 | `evergreen` | Evergreen | 50 | 4 | evergreen 0.5 | CAPSTONE: half of your harvests replant themselves, free and instantly. |

Notes:

### 🧺 Collector (`collector`, 10 points)

_Bigger finds from every harvest: more drops, and heirloom crops._

| # | Node id | Name | Level | Cost | Effects | Description |
|---|---|---|---|---|---|---|
| 1 | `sharp_eyes` | Sharp Eyes | 5 | 1 | drop_luck 0.15 | +15% more farming drops. |
| 2 | `tidy_rows` | Tidy Rows | 10 | 1 | crop_yield 0.04 | +4% bigger harvests. |
| 3 | `keen_forager` | Keen Forager | 20 | 2 | drop_luck 0.25 | +25% more farming drops. |
| 4 | `green_fingers` | Green Fingers | 35 | 2 | drop_luck 0.35, crop_yield 0.05 | +35% more drops and +5% bigger harvests. |
| 5 | `heirloom` | Heirloom | 50 | 4 | heirloom 0.3 | CAPSTONE: 30% of your harvests are heirloom crops: 60% bigger. |

Notes:

### 💰 Merchant (`merchant`, 10 points)

_Turn the crop into bits: farm goods fetch more at the shop._

| # | Node id | Name | Level | Cost | Effects | Description |
|---|---|---|---|---|---|---|
| 1 | `fair_price` | Fair Price | 5 | 1 | haggler 0.02 | Farm goods sell for 2% more. |
| 2 | `bumper_crop` | Bumper Crop | 10 | 1 | crop_yield 0.08 | +8% bigger harvests. |
| 3 | `good_name` | A Good Name | 20 | 2 | haggler 0.03 | Farm goods sell for 3% more. |
| 4 | `bulk_deal` | Bulk Deal | 35 | 2 | crop_yield 0.1, haggler 0.02 | +10% bigger harvests and 2% better prices. |
| 5 | `haggler` | Haggler | 50 | 4 | haggler 0.15 | CAPSTONE: farm goods sell for 15% more, always. |

Notes:

_Farming has 3 branches, 30 points to buy everything; level 100 earns 20._

## Foraging

### 🪓 Lumberjack (`lumberjack`, 10 points)

_Heavy swings and big trees: the felling chop is the payday._

| # | Node id | Name | Level | Cost | Effects | Description |
|---|---|---|---|---|---|---|
| 1 | `strong_arms` | Strong Arms | 5 | 1 | good_chop 0.04 | +4% chance of a good chop. |
| 2 | `deep_cut` | Deep Cut | 10 | 1 | double_chop 0.04 | Chops land twice 4% of the time. |
| 3 | `heavy_hands` | Heavy Hands | 20 | 2 | good_chop 0.06 | +6% chance of a good chop. |
| 4 | `axe_rhythm` | Axe Rhythm | 35 | 2 | double_chop 0.06 | Chops land twice 6% more often. |
| 5 | `final_cut` | Final Cut | 50 | 4 | final_cut 0.25 | CAPSTONE: a tree you fell yourself pays 25% more (bits and drops). |

Notes:

### 🍃 Naturalist (`naturalist`, 10 points)

_The forest gives more when you look: drops from every swing._

| # | Node id | Name | Level | Cost | Effects | Description |
|---|---|---|---|---|---|---|
| 1 | `bird_watching` | Bird Watching | 5 | 1 | shake 0.03 | Each chop has a 3% chance to shake loose one extra item. |
| 2 | `good_boots` | Good Boots | 10 | 1 | wear_slow 0.08 | Spots wear 8% slower. |
| 3 | `keen_nose` | Keen Nose | 20 | 2 | shake 0.05 | Each chop has a 5% chance to shake loose one extra item. |
| 4 | `bark_reader` | Bark Reader | 35 | 2 | wear_slow 0.12, shake 0.03 | Spots wear 12% slower and +3% shaken drops. |
| 5 | `windfall` | Windfall | 50 | 4 | windfall 1 | CAPSTONE: every grain you finish clean (every chop in its style) shakes loose a full roll of drops, guaranteed. |

Notes:

### 🔎 Grain Reader (`grain_reader`, 10 points)

_Learn the wood: right chops keep the spot fresh._

| # | Node id | Name | Level | Cost | Effects | Description |
|---|---|---|---|---|---|---|
| 1 | `first_notes` | First Notes | 5 | 1 | wear_slow 0.06 | Spots wear 6% slower. |
| 2 | `steady_swing` | Steady Swing | 10 | 1 | good_chop 0.03 | +3% chance of a good chop. |
| 3 | `clean_lines` | Clean Lines | 20 | 2 | wear_slow 0.1 | Spots wear 10% slower. |
| 4 | `master_of_grain` | Master of Grain | 35 | 2 | good_chop 0.05, wear_slow 0.08 | +5% good chops and 8% slower wear. |
| 5 | `clean_cut` | Clean Cut | 50 | 4 | clean_cut 0.2 | CAPSTONE: a chop in the grain's own style hits 20% harder. |

Notes:

_Foraging has 3 branches, 30 points to buy everything; level 100 earns 20._

## Stat names in use (for the Effects column)

- `auto_hours` (used 1x)
- `auto_speed` (used 2x)
- `bite_speed` (used 5x)
- `boss_luck` (used 2x)
- `braces` (used 1x)
- `chum` (used 1x)
- `clean_cut` (used 1x)
- `crop_yield` (used 6x)
- `danger_reduction` (used 2x)
- `double_chop` (used 2x)
- `double_hook` (used 1x)
- `drop_luck` (used 3x)
- `evergreen` (used 1x)
- `final_cut` (used 1x)
- `geode` (used 1x)
- `gold_rush` (used 1x)
- `good_chop` (used 4x)
- `haggler` (used 4x)
- `heirloom` (used 1x)
- `hot_streak` (used 1x)
- `lifeline` (used 1x)
- `magnet_save` (used 1x)
- `ore_yield` (used 2x)
- `rare_luck` (used 3x)
- `reactor_cool` (used 1x)
- `rich_chance` (used 3x)
- `salvage` (used 1x)
- `seed_back` (used 3x)
- `shake` (used 3x)
- `slips` (used 3x)
- `treasure_luck` (used 2x)
- `vault_gem` (used 3x)
- `wear_slow` (used 5x)
- `windfall` (used 1x)
- `wyrmhole_chance` (used 3x)
