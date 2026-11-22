# Accessories + Light skills tab (tools-smithing step 8)
Status: built on design (rules, Tools tab, shop basics, drops, Light skills tab). Delete when design lands.

## Redesign 2026-11-22 (owner direction, NOT built; replaces the per-skill 2-slot model below)
- Accessories are **shared**, not tied to 2 templates per skill: a **global** accessory (works for every skill, or for all combat) or a **skill-specific** one (that skill, or a combat class).
- Slots: **1 main slot + 1 slot per skill** (and per combat class?). The main slot can hold a global OR a skill accessory and gives a **bigger bonus** there; skill slots hold skill-specific ones.
  You keep a good skill accessory in its skill slot, and can promote a great one to main. No need to re-equip every time you change skill.
- **1 trait each, from a unique accessory pool** (not tool traits). Bigger buffs than parts. Scales with tier. Obtainable in small steps so players get build identity without a perfect 3-part combo.
- Accessories replace the old static pet stat boosts: they are the static stat layer that defines playstyle.
- Skill-specific examples: +5 foraging power, +5% mining xp, or real engine stats. Global ones define playstyles.
- Design rules from the owner: NOT plain "more rare drops", and NOT sell value (players would swap it in only to sell).
- To do: brainstorm the global and skill trait pools with the owner (they want help with ideas), then rework `configs/accessories.toml`, `services/accessories.py`, the Tools tab and the shop basics.
### Decided in the accessory interview (2026-11-22)
- **Main slot = x2** the accessory's value (a skill slot gives x1). Two copies of the same stat stack (a copy in main + a copy in the skill slot), so a dialed-in build wants duplicates at a high tier.
- **Global accessories are feature boosts** (they define HOW you play, not just a number). A global accessory only drops once you have unlocked its feature (so it is never dead in your bag).
- **Skill-specific pool is ~70% real skill stats** (bigger numbers: wyrmhole chance, boss luck, seed back, double chop, ...) and **~30% flat power or xp** (smaller numbers). Giving up the xp/power for a specific stat must be a real, noticeable choice.
- Tier scaling like parts (T1-T8). 1 trait per accessory.

### DRAFT pool (owner reacts; every number TODO(balance))
Global (feature boosts, drop only after the feature unlocks):
- **Courier's Seal**: +% xp and reward from shipments. **Town Crier's Badge**: +% xp and drops from community trees. **Wyrmcaller**: bigger wyrmhole rewards. **Hunter's Mark**: more from minibosses and fishing bosses.
- **Delver's Compass**: more xp and drops from dungeons. **Foundation Seal**: bigger Releaf Foundation contributions. **Gem Polish**: reactor gems are stronger. **Workshop Apron**: more smithing xp and a better quality roll.
- **Pet Bond**: pets earn more xp and haul more (replaces the old static pet boosts).
- Owner had no preference on: Part Finder, Opening Strike, Bit Magnet (kept out of the draft; could return).
Skill-specific: ~70% real stats from what the engines read today (mining: wyrmhole_chance, vault_gem, braces, magnet_save, reactor_cool, auto_hours; fishing: boss_luck, chum, slips, treasure_luck, net_cast; foraging: double_chop, clean_cut, evergreen, final_cut; farming: seed_back, crop_yield, golden_chance, heirloom) and ~30% `power` / `scholar` (xp).
Combat: class accessories (see open question below).



Accessories are where the STAT bonuses live now (enchants are abilities only; part traits are generic only).

- **What:** item instances (like parts and tools), template ids `acc_<skill>_<name>` in `configs/accessories.toml`:
  skill, name, emoji, rarity, base stats (`{stat = amount}`), trait slots by rarity. Each skill has **2 accessory slots**
  (`Skill.accessory_ids: list[int]`, JSON field, no migration). Their stats are merged in `equipment.equipped_stats` next to the tool's,
  so every engine reads them with no engine changes.
- **Per-skill trait pools** (in accessories.toml): the skill traits leave the part pool and move here, plus the retired stat enchants:
  - mining: Vein Sense (rich_chance), Ore Bounty (ore_yield), Steady Hold (danger_reduction)
  - foraging: Sharp Cut (good_chop), Seasoned (wear_slow), Steady Hold (danger_reduction)
  - fishing: Lure (bite_speed), Deepcall (rare_luck)
  - farming: Fertile Blade (crop_yield), Gleaner (drop_luck)
  - all skills: Scholar (xp) as a rarer trait
  Part traits keep only the generic ones (power_core, scholar_edge, appraiser_eye, lucky_charm = rare_luck, bountiful = drop_amount); more can come later.
- **Getting them:**
  - Basic accessories (no traits, small fixed stat) in the Shop, one or two per skill. Bought with bits.
  - Rarer ones (rolled traits, 1 to 3 by rarity) drop from that skill's actions, rolled where the part roll is (`maybe_drop_part`'s callers),
    with a small chance (TODO(balance)). Tradeable, like parts.
- **UI:** the Tools page gets an **Accessories** tab: your accessories by skill, the 2 slots per skill, equip/unequip dropdowns.
- **Light skills tab:** the Skills page (`screens/skills.py`) becomes a `TabsScreen` with "Skills" (the 4 now) and "Light skills"
  (Smithing: level, xp bar, max part tier, next unlock). Driven by a small list so later light skills just appear.
- Tests: equip 2 max per skill, stats reach `equipped_stats`, part pool now generic only, shop basics buyable, drops roll traits from the
  right pool, Light skills tab renders (hub layout test).

### Equip pages: class and skill pages (owner direction 2026-11-22, NOT built)
- **Combat**: each class has its own page: class level, description, the abilities you have (from the equipped weapon), a slot for that class's **weapon** and a slot for that class's **accessory**.
  Plus one global accessory spot (the main slot). **You change class by picking a class on the Class page, not by equipping a weapon** (today the weapon in the combat slot picks the class: `combat.class_for`, `equipment`). Each class keeps its own weapon equipped.
- **Skills** work the same way: a page per skill with its level, description, a **tool** slot and an **accessory** slot (no "pick a skill" step).
- Draft is enough for the pool; tune numbers when built. Weapon types and the crafting menu come next (`docs/plans/weapon-types.md`, not started).
- Impact to check when building: `services/equipment.py` (combat slot becomes per-class), `Skill.accessory_ids`, `services/combat.build_player`, the Tools tab, `screens/` class tab, tests pinned to the single combat slot.
