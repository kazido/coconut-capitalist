Status: DESIGN IN PROGRESS (owner interview 2026-11-22). Weapon trait list and part rules decided; tool trait list, amounts and build not started.

# Separate weapon parts and tool parts

## Decided
- **Weapon parts are 2: Core + Binding** (core = blade / limbs / crystal / face; binding = grip / string / handle / strap). Tools keep Base / Trim / Accent. Weapons are smithed from weapon parts only, tools from tool parts only.
  Needs T1-T8 art for both weapon parts (16 icons, via `make-emoji`, owner approves). Same power-per-tier table as tools for now (TODO(balance): 2 parts vs 3).
- **Drops**: combat is the main source of weapon parts (by zone/area tier); gathering actions also have a small trickle (about a tenth of the tool-part rate) so non-fighters can build a weapon.
- **Stacking is allowed**: the same trait can sit on both parts and add up. Builds are meant to differ: stack one trait, or spread. Hard caps on the dangerous stats (Violent: 30% total).
- **Traits rolled and kept per part, by tier** (applies to weapon parts; whether tool parts follow it is still to decide):

| Part tier | Rolled | Kept per part | Weapon total |
|---|---|---|---|
| T1-T2 | 1-2 | 1 | 2 |
| T3 | 3 | 1 | 2 |
| T4 | 3 | 2 | 4 |
| T5-T6 | 3-4 (T5 is where 4 starts) | 2 | 4 |
| T7 | 3-4 | 3 | 6 |
| T8 | 4 | all 4 | 8 |

- **Weapon traits (9)**. Combat engine hooks needed for each (today a weapon only contributes its power in `combat.build_player`):
  - Offense: **Keen Edge** (+crit chance), **Brutal** (+crit damage), **Swift** (+speed), **Violent** (after you use a skill, % chance to act again at once; no chain on the bonus move; total capped at 30%).
  - Defense: **Vital** (+max hp), **Bulwark** (+defense), **Thorns** (reflect a % of damage back; reuses the `reflect` effect).
  - Sustain: **Leech** (heal a % of damage dealt), **Second Wind** (regen a % of max hp per turn).
  - Rejected: Quickened (cooldown tricks break skill balance), Warding, Flow, Piercing, utility/xp traits. No plain "+damage %" trait on purpose (Power Core already adds power; avoids a damage meta).
- Amounts per quality grade are TODO(balance); the other stats must be strong enough that a non-damage stack feels strong in its own way (sim row in `scripts/balance.py`).

## Later (owner ideas)
- A drop that levels up a trait (a one-time boost).
- Cadrega City **Customs shop**: swap parts out to try different traits (builds on `smithing.swap_part`).

## Tool traits (decided 2026-11-22; amounts TODO(balance))
- **11 tool traits = 3 generic + 2 signature per kind.** Generic (any tool): **Power Core** (power), **Scholar's Edge** (skill xp), **Bountiful** (drop amount).
  Signature (only that kind can pick them): pickaxe **Vein Sense** (rich lodes) + **Steady Hold** (less pressure); axe **Sharp Cut** (good chops) + **Seasoned** (spots wear slower);
  rod **Lure** (faster bites) + **Forgiving Line** (stat `slips`, one more wrong arrow forgiven); can **Fertile Blade** (crop yield) + **Gleaner** (drop luck).
- Leaving tools: Lucky Charm, Appraiser's Eye (selling is a bad stat: players would swap it in only to sell), Deepcall (duplicates Lucky Charm), Ore Bounty (overlaps Bountiful).
- Tool parts follow the SAME tier table as weapon parts (rolled and kept traits grow with tier; stacking allowed). A part can hold generic and kind-specific traits; kind-specific ones
  are only pickable when smithing that kind. A part whose traits don't suit what you're smithing is trade fodder.
- Accessories are redesigned separately: `docs/plans/accessories.md` ("Redesign 2026-11-22").

## Touch points
`configs/smithing.toml` (trait tables, part types per family, `fresh_traits`), `registry/models.py`, `services/smithing.py` (`smith`, `_fits`, `roll_part`, `swap_part`),
`services/equipment.py`, `services/tool_effects.py` (`WEAPON_KINDS`), `services/combat.py` (`build_player` + engine hooks), `screens/smithing.py`, part drop tables, `configs/items.toml`
part items, `configs/accessories.toml`, plus tests pinned to generic parts and `balance-check`.

## Done when
A weapon can only be smithed from weapon parts, tool parts can't go into weapons, the weapon traits work in a fight, drops and the Parts tab show both kinds, and the plan docs / STATUS are updated.
