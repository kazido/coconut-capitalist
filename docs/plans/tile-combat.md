Status: approved design (owner interview 2026-11-25); slice 1 built (single battle from Slime Hill's combat zones: services/tactics.py, api/tactics.py, pages/Battle.tsx); slice 2 begun (the board is a Phaser scene, scenes/battle/; plan freely then READY; effects): hover-aim, bow (rays, 2x2 volley) and staff (line, plus blast, chain, diamond, charged Meteor) patterns, Weapon slot in the Tools tab; more weapon kinds and bigger boards not started; slices 3-4 not started

# Tile combat

The owner's design, from an interview. Combat moves from the bot's menu battles to tile tactics. If it works, it becomes all of combat.

## Rules
- **Board:** single battles use a small grid (start 5 tall x 10 wide); later areas get bigger grids for bigger attacks and more foes.
  Dungeon fights take place on the dungeon's own board (slice 3).
- **Turn order:** the existing Summoners War speed meter (`configs/combat.toml`, `services/combat.py`).
- **Your turn:** an optional move (up to a move stat in tiles), then one skill; the skill ends the turn. Some skills move you (dash, leap,
  knockback-self), which makes them worth having on a weapon.
- **Patterns are per skill:** each skill has a tile pattern relative to the user and facing (e.g. 3 in front, a line of 3, all 8 around,
  a ranged tile). The weapon kind picks the class and its skills (classes by weapon, as in the bot); class levels unlock more.
- **Enemies:** no telegraph for normal attacks. Read the enemy, know its reach. Only a **charged big hit** is shown in advance (tinted
  tiles for one turn) so you can step out or block.
- **Timing presses only on crits and blocks:** a crit roll opens a short press (miss/good/perfect scales the crit); blocking a charged hit
  opens a block press. The server rolls and decides (skill-check rule); the client reports quality 0..1.
- **Keep from the bot:** classes by weapon, the 37 enemies + art + drops, zones per area, party/group boss (later).

## Look
Flat top-down tile grid, each unit as its existing sprite on a tile, pattern previews as tinted tiles, damage numbers and hit
flashes (pixel, skippable on Low effects). A side-on stage view may be tried later.

## Slices
1. **Single battle:** an area's combat zone (Slime Hill) → Explore → 5x10 fight vs 1-3 foes from the zone (existing `roll_foes`),
   sword skills with patterns, speed meter, charged-hit telegraph, crit/block presses, loot + xp. Server owns board state.
2. More weapon kinds and skills that move you; bigger boards per area.
3. Dungeons on their own board. 4. Party/group boss.
