Status: PHASE 1 BUILT on the `worktree-agent-a4710b0a86dab8603` branch (12 types, pools, smithing menu), not merged. Open: art, balance, elements, chase weapons.

# Weapon types, crafting menu, elements, chase weapons

Builds on `weapon-parts.md` (Core + Binding parts, 9 weapon traits) and `accessories.md` (a weapon slot + accessory slot per class; the class is picked on the Class page).

## Decided
- **Crafting**: for each class (melee, ranged, mage, tank) pick a weapon TYPE from a dropdown (2-3 per class max), then the parts. Needs a good menu: ui emojis, the same style as other menus, enough info to choose.
- **12 types** (kind ids need new tool templates, `WEAPON_KINDS` entries and art):
  Melee: Sword, Axe, Daggers. Archer: Bow, Crossbow, Sling. Wizard: Wand, Staff, Orb. Tank: Shield, Mace and board, Gauntlets.
- **Skills**: each weapon type has its OWN skill POOL (about 8); class level unlocks them and the player slots 4 (the loadout picker stays). Pools share basics: e.g. all bows share a basic arrow;
  crossbows share a weaker multi-hit basic. The 3rd and 4th skills usually depend on the type. About 90+ skills to author: do it type by type, 4 basics first, then unlockables.
- **Skill unlocks depend on WEAPON TIER**: slots 1-4 are the starters (T1), slot 5 at T3, 6 at T5, 7 at T7, 8 at T8. Chase weapons: lower tier = fewer unique skills (T2-T3: one fun skill; T7: four).
- **Dropped chase weapons**: named, NOT craftable, with their own special skill sets, dropping from specific areas at low odds; some weaker named drops too. All 4 classes. Rule: crafted weapon = skills by type, dropped weapon = its own set.
- **Elements** (owner-edited, see `weapon-elements.md`): Frost, Fire, Storm, Holy, Shadow, Earth (poison cut). BOTH weapon parts can carry one; elements apply to every class. Elements apply to EVERY attack as a chance per hit (no imbuing: it would just
  buff the basic and one AOE). Only doubled elements (Resonance) and 3 special pairs (Firefrost, Eclipse, Maelstrom) are named; other pairs are basic.
- **Skill design**: the OWNER designs most class skills themselves (`weapon-skills.md` explains the CSV worksheets `weapon-skills.csv`, `weapon-types.csv`, `chase-weapons.csv`); Claude builds what they write.
- Tools stay as is (no special tool drops); the old pixel art question is the owner's later call.

## Built (phase 1)
- **Kind ids**: melee `sword`, `battleaxe` (the foraging tool kind `axe` stays), `daggers`; archer `bow`, `crossbow`, `sling`; wizard `staff`, `wand`, `orb`; tank `shield`, `mace`, `gauntlets`.
  `WEAPON_KINDS_BY_CLASS` / `WEAPON_KINDS` / `WEAPON_TEMPLATES` in `cococap/constants.py` (templates `tool_<kind>_starter`); `[classes.*].weapons` in `configs/combat.toml`;
  profiles in `configs/tools.toml` (new ones are copies of the class's old weapon, TODO(balance)); every weapon trait fits every kind.
- **Pools**: `[weapons.<kind>]` in `configs/combat.toml`, 8 skills each from `weapon-skills.csv` (`kit` entries have `level` = class level and `tier` = weapon tier).
  Slots 1-4 are tier 1 / class level 0, slots 5-8 open at tier 3, 5, 7, 8 and class level 6, 10, 15, 20. The loadout is saved per weapon kind (older saves under the class id still read).
- **Weapon tier** = the LOWEST of its part tiers (`smithing.weapon_tier`); a weapon without parts (starter template) is tier 1. Class xp stays per class: switching sword -> daggers keeps your Melee level.
- **New engine hooks** (skill fields / effect kinds, all tested in `tests/test_weapon_types.py`): `execute_below`/`execute_mult`, `kill_below` (bosses are immune), `always_crit`,
  `pierce`, `lifesteal`, `ramp`/`ramp_cap` (Ratchet), `combo_gain`/`combo_bonus` (gauntlets), target `all_allies`, effects `cleanse`, `restore`, `soulbind`. Multi-hit uses the old `hits`.
- **Screens**: Smithing step 0 is one dropdown (4 tools + 4 classes); a class opens a second dropdown of its weapon types with their identity text. The Class page lists the equipped
  type's pool with locks by class level AND weapon tier, and switches between every owned weapon type.
- Cleave now recharges in 2 (the worksheet), and the old wizard fire/frost/storm skills are no longer in any pool (elements are a later phase).

## Open (interview next, one theme at a time)
Art: `ui_weapon_<kind>` icons for the 8 new kinds (they borrow their class icon), weapon-part art per type, the tool-name format. Balance of every new number.
Tempest and the special pairs under no-imbue (see `weapon-elements.md`); skill-kind emojis on the Class page; the skill pool per type (owner's CSVs, see `weapon-skills.md`); chase weapon list and areas; weapon-type art; migration of today's sword/bow/staff/shield.
