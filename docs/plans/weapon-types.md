Status: DESIGN IN PROGRESS (owner interview 2026-11-22). Types, skill model and element carriers decided; element effects, skill pools and chase weapons open. Not built.

# Weapon types, crafting menu, elements, chase weapons

Builds on `weapon-parts.md` (Core + Binding parts, 9 weapon traits) and `accessories.md` (a weapon slot + accessory slot per class; the class is picked on the Class page).

## Decided
- **Crafting**: for each class (melee, ranged, mage, tank) pick a weapon TYPE from a dropdown (2-3 per class max), then the parts. Needs a good menu: ui emojis, the same style as other menus, enough info to choose.
- **12 types** (kind ids need new tool templates, `WEAPON_KINDS` entries and art):
  Melee: Sword, Axe, Daggers. Archer: Bow, Crossbow, Sling. Wizard: Wand, Staff, Orb. Tank: Shield, Mace and board, Gauntlets.
- **Skills**: each weapon type has its OWN skill POOL (about 8); class level unlocks them and the player slots 4 (the loadout picker stays). Pools share basics: e.g. all bows share a basic arrow;
  crossbows share a weaker multi-hit basic. The 3rd and 4th skills usually depend on the type. About 90+ skills to author: do it type by type, 4 basics first, then unlockables.
- **Dropped chase weapons**: named, NOT craftable, with their own special skill sets, dropping from specific areas at low odds; some weaker named drops too. All 4 classes. Rule: crafted weapon = skills by type, dropped weapon = its own set.
- **Elements**: Frost, Fire, Storm, Poison, Holy, Shadow, Earth (Earth and Metal are one element). BOTH weapon parts (Core and Binding) can carry an element, so a weapon is none, one, doubled, or a mixed pair
  (7 doubles + 21 mixed pairs). Every combo gets a name. Elements apply to every class (a frost sword, a fire bow).
- Tools stay as is (no special tool drops); the old pixel art question is the owner's later call.

## Open (interview next, one theme at a time)
What each element does on its own; what a doubled element does; special pair interactions (fire+frost, holy+shadow, storm+earth, ...); combo names; the skill pool per type; chase weapon list and areas; weapon-type art; migration of today's sword/bow/staff/shield.
