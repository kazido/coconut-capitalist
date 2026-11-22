Status: DESIGN IN PROGRESS (owner interview 2026-11-22). Types, skill model and element carriers decided; element effects, skill pools and chase weapons open. Not built.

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

## Open (interview next, one theme at a time)
Tempest and the special pairs under no-imbue (see `weapon-elements.md`); skill-kind emojis on the Class page; the skill pool per type (owner's CSVs, see `weapon-skills.md`); chase weapon list and areas; weapon-type art; migration of today's sword/bow/staff/shield.
