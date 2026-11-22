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
