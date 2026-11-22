Status: owner-edited design (2026-11-22). Rules and effects below are the owner's; numbers are TODO(balance). Part of `weapon-types.md`. Not built.

# Weapon elements

Six elements: **Frost, Fire, Storm, Light, Shadow, Earth** (Light was called Holy) (Earth and Metal are one). Poison is cut. Each weapon part (Core and Binding) carries ONE element or none, and elements work for every class.
Already in the engine today: frost chills, fire burns, storm chains, and a fire or storm hit on a chilled foe is x1.5 ("shatter").

## How elements work (owner decision 2026-11-22)
Parts GET their element from the two wizards (`forge-imbuing.md`). Below, "no imbuing" means skills are not imbued:
**No skill imbuing.** A weapon's elements apply to EVERY attack it makes (the imbue-2-of-4 idea is dropped: players would only imbue the basic and a short-cooldown AOE and never use the rest).
Because riders now fire on every hit, frost and fire (and the other status riders) are a **chance to apply** per hit, not guaranteed. TODO(balance): about 25% per hit per element; a doubled element has a higher chance plus its Resonance.
A weapon with one element applies it; two different elements both apply independently; the same element twice is a Resonance.

## 1. Single element (rider on every hit)
| Element | Rider | Notes |
|---|---|---|
| Frost | Chance to chill the foe: it hits weaker for a few turns | exists |
| Fire | Chance to burn the foe over time | exists |
| Storm | Chance to chain smaller damage to up to 2 more enemies; with only 1 enemy it chains 2 smaller hits into the same one | exists, reworked |
| Light | Heals you a little when you hit | new |
| Shadow | Places a %hp execute threshold on the enemy that grows with each hit (no chance needed: it builds up) | new |
| Earth | Ignores part of the foe's defense, small stun chance | new |

## 2. Doubled element: Resonance (both parts the same)
Named, and shown with the element emoji twice. Resonances not touched by the no-imbue change keep your wording.
| Name | Element | Resonance |
|---|---|---|
| Glacial | Frost x2 | Chilled foes sometimes freeze solid and skip a turn |
| Inferno | Fire x2 | When a burn ends or the foe dies, it explodes for the burn damage left, hitting the others too |
| Tempest | Storm x2 | PROPOSAL (was "imbued skills hit twice"): each storm chain triggers twice, including the original chain attack. Hitting twice on every skill would be too strong. Confirm. |
| Radiant | Light x2 | Doubles your own healing (crits included) and heals your lowest-hp ally for half the amount |
| Umbral | Shadow x2 | A bigger %hp execute threshold that grows, plus a small chance to execute the enemy outright on a hit |
| Tectonic | Earth x2 | Heavy skills always stun, and defense shred stacks |

## 3. Special pairs (the only named mixed combos)
Each has its own emoji and is meant to feel the strongest. Reworked for "every hit" elements (PROPOSALS marked; confirm or rewrite).
| Name | Pair | Effect |
|---|---|---|
| Firefrost | Fire + Frost | PROPOSAL: when an enemy becomes both chilled and burning, both effects are consumed and it explodes to every enemy on the field, applying slow and burn. Once per enemy per application, so it can't fire every hit. |
| Eclipse | Light + Shadow | PROPOSAL: instead of alternating hits, each turn you act raises your heals and the execute thresholds a little, until the battle ends (capped). |
| Maelstrom | Storm + Earth | Chains hit every enemy and can stun and lower defense |

Every other mixed pair is **basic and unnamed**: it gets both riders, each on its own chance (e.g. Earth + Frost = slowed enemies have a higher stun chance).

## 4. Art needed (new pixel emoji)
6 element emoji; resonances reuse the element emoji twice (no new art); 3 special-pair emoji (Firefrost, Eclipse, Maelstrom).

## Open
Tempest and the two special-pair proposals above; how elements show on enemies (resistances? weaknesses?) and which enemies/zones lean on which element; per-hit proc chances and Resonance strength (balance).
Class page: a small emoji beside each skill for its KIND (single target, multi-hit, AOE, self buff, heal, ...), a generic emoji per kind used for every class. Needs a ui emoji set for these kinds.
