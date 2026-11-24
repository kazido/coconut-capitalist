# Area mechanics: special skill features unlock by area

Status: BUILT (2026-11-24), not merged. Open: pet dealer stock/prices (`[pets.dealer]`), balance of radar/reactor without level gates, `ui_pet_dealer` icon, party-tree chopping is not gated per member (only starting it is).

## Rule
Skills already open by area (`[[gate]]` in `configs/areas.toml`). Their special mechanics still open by skill level alone
(`radar.unlock_level`, `quests.min_level`, `book.min_level`, `pots.min_level`, `magnet.level`, `reactor.gem_slot_level`,
`releaf.min_level`, `farming.market.min_level`, shipment `unlock_level`). Move each to a `[[gate]]` feature: **area only, no level.**
Skill level stays as a scaler (radar tiers, shipment sizes), not an unlock. Once open, a feature stays open (farthest area reached, as now).

## Placement
| Skill | Feature | Area | Why |
|---|---|---|---|
| Fishing | Daily/weekly quests | Slime Hill | first-hour goals teach the loop |
| Fishing | Pots | Twilight Desert | passive, best after the basics |
| Fishing | Personal Collection Book | Twilight Desert | new fish found nowhere else |
| Fishing | Radar | Cadrega City | a machine that aims at rare fish |
| Fishing | Community Book + monthly goals | Cadrega City | the city's notice board |
| Fishing | Bosses, treasure, records, net cast, double hook | unchanged | they happen in the waters |
| Mining | Magnet | Rust Belt | first convenience, mining's home |
| Mining | Reactor (levels, prestige, auto-miner, gem slots) | Cadrega City | the engine you build up |
| Mining | Wyrmholes, descent | unchanged | inside mines; useful only with a reactor |
| Foraging | Private trees, grains, wedges | Aerial Glades | home |
| Foraging | Community tree | Aerial Glades | shared, same for everyone |
| Foraging | Party tree | Star Kingdom | first party version of a skill |
| Foraging | Releaf Foundation | Star Kingdom | late-game restoration meter |
| Farming | Farmer's Market | Cadrega City | home, a city of markets |
| Shared | Personal shipments | basic: skill's home area; hard: next area with that skill's spots | |
| Shared | Pet house | Twilight Desert | cosy side activity |
| Shared | Pet dealer (NEW) | Star Kingdom | sells rare pets for a premium |
| Shared | Trading, casino, minigames, parties | unchanged (always open) | social, not a place |

Cadrega City becomes the machine-and-community city (Radar, fishing community, Reactor, Market).

## Community features (one server-wide pool)
Area gates who may JOIN, not who is allowed to finish it. Goals scale with the active contributors so a few early players can finish
them and late arrivals are never locked out (Releaf already counts `active_days` foragers; apply the same to the fishing book/monthly goals).

## Open questions
- Pet dealer: stock, premium (x price), rotation, which pets, currency.
- Balance: radar/reactor lose their level gate, so check early power spikes (`balance-check`).
- Fishing Radar and Reactor both in Cadrega: check the area screen is not crowded (Map tabs).
- Migration: players below the old level who already passed the area keep their access; nothing is taken away.
