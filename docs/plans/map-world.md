# Map-first world: the ship is the main menu

Status: APPROVED (2026-11-22). Phases 1-4 BUILT; phase 5 (later plans) and the balance/art follow-ups below are open. Supersedes and absorbs `area-gating.md` (its `[[gate]]` table + `services/areas.py: gate/require`
become the unlock mechanism here).

## Why
The global shop and the flat Skills page make the world feel like a menu, not a journey. The ship and the map become the heart of the game:
you travel, and each area has its own merchants, sites and themed skill spots. Skills come one at a time as you travel, so new players learn
each mechanic in turn. The owner may wipe the live DB after this is tried on the test DB, so no old-player migration is planned.

## Decisions (owner interview)
- **No global shop.** The Play page's Shop row becomes a **Map** row/button. The Skills page goes away; skills are reached through the map.
- **Map screen** = the main hub: ship upgrade + fuel (moved from `screens/ship.py`), then home-screen-style rows/buttons for everything at the
  current area (merchant, sites, skill spots).
- **Ship upgrade screen** says: upgrading lets you travel farther AND gives **+1% XP to all skills per ship level**.
- **Skills unlock by area, then by level in that area's first skill:**

  | Area | New | Unlock |
  |---|---|---|
  | 1 Slime Hill | Fishing, then Combat | combat at fishing lvl ~5 |
  | 2 Twilight Desert | first (rough) shop + selling | on arrival |
  | 3 Rust Belt | Mining, then Smithing; traveling merchant | smithing at mining lvl ~5 |
  | 4 Cadrega City | Farming | on arrival |
  | 5 Aerial Glades | Foraging; black market | on arrival |
  | 6-7 Star Kingdom, The Void | no new skills: 1-2 better themed spots for any mix of skills; special sites (e.g. Star Kingdom forge) | on arrival |

- Every skill spot is **themed to its zone** (fish, trees, mines, farms, enemies); later zones bend the rules a little.
- **Selling** only after the area-2 shop unlocks. Anything sells anywhere at base price; each area's merchant pays +25-50% for a few item kinds.
- **Each area's shop** sells better items the farther you go: more shop items are needed, each assigned to an area.
- **Tool parts early:** the area-2 shop sells basic parts; the traveling merchant (area 3+, a random unlocked area each day) sells better/odd ones.
- **Story:** a short arrival message the first time you reach each area + one line of dialogue per merchant/site.
- Ship `skill_floors` must change: today every tier needs all 4 gathering skills, which a player cannot have before Cadrega/Aerial Glades.

## Build phases (each lands on its own)
1. **Data:** `configs/areas.toml` per area: `skills`, `sites`, `shop` (items + price), `sell_bonus` (item kind -> mult), `arrival_text`;
   `[[gate]]` rows for skills/features (area + optional skill level). Models in `cococap/registry/models.py`, checks in `loader.py`.
   Fix `skill_floors` to only name skills open by then.
2. **Rules** (`cococap/services/`): `areas.gate/require` (from `area-gating.md`), which skills/sites a `User` can use, area shop buy/sell
   (reuse the current shop/market service code), sell price = base x area bonus, +1%/ship level XP where XP is granted.
3. **Screens:** new `screens/map.py` (folds in `ship.py`); Play page Shop row -> Map; drop `shop.py` and `skills.py` from the hub;
   skill screens open from the map at the area's spot; locked rows show the unlock text.
4. **Content:** extra shop items per area (`add-item`), themed spots per area (`add-location`), arrival/NPC text.
5. **Later, own plans:** traveling merchant, black market, Star Kingdom forge, late-zone rule twists.

## Skill spots: fixed + 1 rotating (owner)
- A skill is NOT in every area after it opens. `[area].skills` lists the skills with fixed spots there. A skill's locations go to its
  host areas IN ORDER, two each (1st host: locations 1-2, 2nd: 3-4, ...), so difficulty and materials climb as you travel. Their levels
  spread the ladder from 1 to 50 (rounded down, so the first steps stay small). Leftovers (`Location.fixed = False`) are the rotating pool:
  one a day for everyone (`areas.rotating_location`), shown in its themed area at its ladder level.
- Hosts now: fishing 1,2,4,6; combat 1,2,3,5,7; mining 3,4,6,7; farming 4,5,7; foraging 5,6,7.
- Every material must stay gettable from a fixed spot you can reach. Guard: `test_every_fuel_and_ship_part_comes_from_skills_already_open`.

## Built
- Phase 1: `Gate` + `[[gate]]`, `Area.skills/arrival_text/shop/sell_bonus`, `Location.fixed`, loader checks; ship floors and fuels only
  use open skills.
- Phase 2: `services/areas.py` gate rules (`gate_problem/is_open/require`), `spots_at`, `open_location_list` (spots of the area you are IN),
  `next_location_hint` ("No mining here. Try ..."), `merchant_sells`, `ship_xp_bonus` (in `party.xp_multiplier`); shop buy = this area's
  merchant, sell = anywhere after the shop gate x `sell_bonus`; farming zones are a list; skill screens show the hint instead of
  crashing where a skill has no spots. Tests: open world by default, `@pytest.mark.world` for map tests.

## Open (phase 3+)
- Phase 3 built: `screens/map.py` (area header + world map picture, one row per skill this area has with its spots or why it is
  shut, today's bonus spot, the Merchant row (the old Shop page, now this area's merchant), a Ship row, "Sail to..."; the first
  arrival shows the area's `arrival_text`). The Ship page keeps build/upgrade, fuel and overdrive and says "+1% xp per ship level".
  Home: Map replaces the Skills and Shop rows, Travel left the bottom row; `screens/skills.py` is gone. Smithing (the forge) shows
  on every area's map once it opens. Slash commands (/mine, /shop, ...) still open their pages directly (the rules still apply).
- Phase 3 left over: an NPC line per merchant/site; traveling merchant and black market rows (phase 5); a `ui_map` icon.
- Materials of a skill's rotating-pool spots (its top locations) only drop on their day: move them into fixed spots' tables (phase 4).
- Spots are now in new areas (e.g. Slime Hill's mines are Rust Belt's): rename/re-theme them (content/art pass).
- Community/party trees still pick forests on the ladder by forest number (`foraging.zone_level`); realign in the balance pass.
- Fishing quests/goals draw from waters open by quest level (pond + river): fine, but recheck variety in the balance pass.
- Shop item lists beyond the current priced items; early tool parts in the area-2 shop (phase 4).

## Phase 4 (content)
- 4a BUILT: Travelling Merchant (one of your reached areas each day, per player) and Black Market (Aerial Glades) open by their gates,
  sell only where they stand, and have Map rows. market.toml's unlock_area is gone.
- 4b BUILT: every area shop from Twilight Desert on sells parts of its tier (T1..T6, never T7+), one random trait, 1.5x the merchant's
  price (Parts tab). Part drops use the area you are in and never give T1 (T1 weight moved to T2); T2 drops roll 2 traits.
- 4c BUILT: farm zones grow every seed whose field level is <= the zone's level (top fixed zone grows all); Storm Garden also drops the
  T7/T8 dungeon keys. Guard: test_nothing_drops_only_at_rotating_spots.
- 4e BUILT: merchant_line per area shop, a line for each part shop and the forge, shown on the Map.
- 4d BUILT (owner approved 2026-11-22; migration 0016 swaps saved ids in settings, skill data, community state and stat names):
  only FIXED spots that moved away from their theme. Rotating spots already sit in their
  themed area and keep their names. Needs a migration of saved ids (settings.zones, crab pot waters, stats) + config keys
  (locations, fishing waters, mining mines, combat zones, drops tables, art sprite tomls) + emoji files; lands on master alone.
  Combat zones keep their enemies (themed for the old area) until a content pass. ART TODO: the 28 `location_<new id>` emoji
  need re-rendering/uploading (sprite keys are renamed; until then the plain fallback emoji shows).

  | Skill | Area | old id -> new id (name) |
  |---|---|---|
  | mining | Rust Belt | slimy_burrow -> scrap_shaft (Scrap Shaft); gumdrop_quarry -> rivet_pit (Rivet Pit) |
  | mining | Cadrega City | duskstone_quarry -> sewer_dig (Sewer Dig); glassfall_caverns -> vault_tunnels (Vault Tunnels) |
  | mining | Star Kingdom | scrapheap_tunnels -> starglass_mine (Starglass Mine); foundry_depths -> crown_quarry (Crown Quarry) |
  | mining | The Void | subway_catacombs -> void_drift (Void Drift); clockwork_vaults -> nullstone_pit (Nullstone Pit) |
  | fishing | Cadrega City | oilslick_canal -> lock_basin (Lock Basin); rustwater_reservoir -> fountain_square (Fountain Square) |
  | fishing | Star Kingdom | cadrega_canals -> comet_pond (Comet Pond); grand_harbor -> crown_harbor (Crown Harbor) |
  | foraging | Aerial Glades | slimewood_thicket -> cloudpine_grove (Cloudpine Grove); jellybough_grove -> breeze_thicket (Breeze Thicket) |
  | foraging | Star Kingdom | duskthorn_scrub -> silverleaf_wood (Silverleaf Wood); oasis_palms -> royal_gardens (Royal Gardens) |
  | foraging | The Void | rustleaf_woods -> ashen_wood (Ashen Wood); cogbark_copse -> null_copse (Null Copse) |
  | farming | Cadrega City | slimeside_garden -> alley_plots (Alley Plots); meadow_farmstead -> wall_farm (Wall Farm) |
  | farming | Aerial Glades | dusk_terraces -> floating_furrows (Floating Furrows); oasis_orchard -> wind_orchard (Wind Orchard) |
  | farming | The Void | scrapyard_allotments -> dark_allotments (Dark Allotments); hydroponic_bays -> echo_beds (Echo Beds) |
  | combat | Aerial Glades | canal_alleys -> gale_cliffs (Gale Cliffs); clockwork_district -> sky_ruins (Sky Ruins) |
  | combat | The Void | cloud_ridge -> rift_edge (Rift Edge); storm_garden -> shadow_garden (Shadow Garden) |

## Verification
Per phase: fresh user sees only fishing; combat appears at the configured fishing level; area 2 opens selling; sell price uses the area bonus;
XP bonus per ship level; Play page has Map, not Shop (`tests/test_hub.py` helpers). Numbers read from the registry. Ruff clean; full suite before
landing phase 3; try a fresh account on the test DB end to end.
