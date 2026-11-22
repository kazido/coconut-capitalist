# Map-first world: the ship is the main menu

Status: APPROVED (2026-11-22). Phase 1 (data) BUILT; phase 2 next. Supersedes and absorbs `area-gating.md` (its `[[gate]]` table + `services/areas.py: gate/require`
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

## Skill spots: fixed + 1 rotating (owner, phase 1)
- A skill is NOT in every area after it opens. `[area].skills` lists the skills with fixed spots there; each such area keeps that skill's
  own 2 themed locations (location n is themed for area ceil(n/2), as before). Locations of areas that do not list the skill have
  `Location.fixed = False`: they are the skill's rotating pool. Phase 2: one bonus spot a day, picked from the pool by area and skill.
- Hosts now: fishing 1,2,4,6; combat 1,2,3,5,7; mining 3,4,6,7; farming 4,5,7; foraging 5,6,7.
- Every material must stay gettable from a fixed spot you can reach. Guard: `test_every_fuel_and_ship_part_comes_from_skills_already_open`
  (combat zones also drop gathering materials). Ship tier floors and fuels were re-picked to only use open skills.

## Built in phase 1
`Gate` + `[[gate]]` rows, `Area.skills/arrival_text/shop/sell_bonus`, `Location.fixed`, `AreaRules.gate/area_index/host_areas`; loader checks
(shop items priced and sold once, no shop before the shop gate, every priced item sold somewhere, floors only name open skills).
Nothing reads the new data yet: services and screens still use the old rules until phases 2-3.

## Open questions (phase 2)
- Location `min_level` still follows the global ladder by n, so mining's first fixed mine (Rust Belt, n=5) opens at level 19. Re-spread levels
  over a skill's fixed spots (e.g. its k-th fixed spot gets an evenly spaced ladder level) when the services switch over.
- Where the rotating spot shows (which area) and whether it is the same for everyone each day.
- Shop item lists/prices beyond the current priced items; early tool parts in the area-2 shop (phase 4).

## Verification
Per phase: fresh user sees only fishing; combat appears at the configured fishing level; area 2 opens selling; sell price uses the area bonus;
XP bonus per ship level; Play page has Map, not Shop (`tests/test_hub.py` helpers). Numbers read from the registry. Ruff clean; full suite before
landing phase 3; try a fresh account on the test DB end to end.
