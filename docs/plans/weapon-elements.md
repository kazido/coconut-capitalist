Status: owner-edited design (2026-11-22). Rules and effects below are the owner's; numbers are TODO(balance). Part of `weapon-types.md`. Not built.

# Weapon elements

Six elements: **Frost, Fire, Storm, Holy, Shadow, Earth** (Earth and Metal are one). Poison is cut. Each weapon part (Core and Binding) carries ONE element or none, and elements work for every class.
Already in the engine today: frost chills, fire burns, storm chains, and a fire or storm hit on a chilled foe is x1.5 ("shatter").

## How elements reach skills (owner rule)
A weapon with 2 elements imbues **2 of its 4 slotted skills**, one per element (Eclipse = 1 holy + 1 shadow skill; a doubled weapon like Inferno = 2 fire skills).
**The player chooses which 2 of the 4 skills get the element, on the Class page** (an AOE with a long cooldown, or a single-target spam skill: that is the choice).
The pick screen comes after the 4-skill picker page is designed. A weapon with one element imbues one skill; none imbues none.
Because each element sits on its own skill, a mixed weapon does NOT need a reduced-strength rider (the old x0.6 idea is dropped unless you want it back).

## 1. Single element (rider on the imbued skill)
| Element | Rider | Notes |
|---|---|---|
| Frost | Chills the foe: it hits weaker for a few turns | exists |
| Fire | Burns the foe over time | exists |
| Storm | Chains smaller damage to up to 2 more enemies; with only 1 enemy it chains 2 smaller hits into the same one | exists, reworked |
| Holy | Heals you a little when you hit | new |
| Shadow | Places a %hp execute threshold on the enemy that grows with each hit | new |
| Earth | Ignores part of the foe's defense, small stun chance | new |

## 2. Doubled element: Resonance (both parts the same)
Named, and shown with the element emoji twice.
| Name | Element | Resonance |
|---|---|---|
| Glacial | Frost x2 | Chilled foes sometimes freeze solid and skip a turn |
| Inferno | Fire x2 | When a burn ends or the foe dies, it explodes for the burn damage left, hitting the others too |
| Tempest | Storm x2 | Hits twice (including the original chain attack). **Confirm:** all your skills, or just the imbued ones? |
| Radiant | Holy x2 | Doubles your own healing (crits included) and heals your lowest-hp ally for half the amount |
| Umbral | Shadow x2 | A bigger %hp execute threshold that grows, plus a small chance to execute the enemy outright on a hit |
| Tectonic | Earth x2 | Heavy skills always stun, and defense shred stacks |

## 3. Special pairs (the only named mixed combos)
Each has its own emoji and is meant to feel the strongest.
| Name | Pair | Effect |
|---|---|---|
| Firefrost | Fire + Frost | If chill and burn both land on one enemy, it explodes to every enemy on the field, applying slow and burn |
| Eclipse | Holy + Shadow | Alternating holy and shadow hits raise your heals and the execute thresholds every turn until the battle ends |
| Maelstrom | Storm + Earth | Chains hit every enemy and can stun and lower defense |

Every other mixed pair is **basic and unnamed**: it just gets both riders on its two imbued skills (e.g. Earth + Frost = slowed enemies and a stun chance).

## 4. Art needed (new pixel emoji)
6 element emoji; resonances reuse the element emoji twice (no new art); 3 special-pair emoji (Firefrost, Eclipse, Maelstrom).

## Open
Tempest scope (above); how the Class page shows and sets the 2 imbued skills; how elements show on enemies (resistances? weaknesses?); which enemies/zones lean on which element.
