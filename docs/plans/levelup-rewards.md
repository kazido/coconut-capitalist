# Level-up screen and level rewards

Status: BUILT (2026-11-22). Open: balance pass (bits per level vs income), level 100 reward, smithing level rewards.

## Why
Owner: every level should give something you can see, and a level-up should be its own screen that lists all of it, including
what the level unlocked (combat at fishing 5, smithing at mining 5, ...). The Map now hides shut things, so the level-up screen is
where the player learns something new opened.

## Decisions (owner)
- Every level in a skill: **bits** and **+0.5% to one of that skill's own stats**, cycling through a short per-skill list.
- Milestones: every 5 levels pet food; every 10 a tool part of your area's tier + bigger bits; 25/50/75 a Familiar Orb; 100 something special.
- Every level-up is its own screen (not a line on the result screen, not a popup), listing bits, the stat, any items and anything
  that opened ("Combat is now open on the Map").

## Design
- **Config** `configs/levels.toml` (new): `bits_per_level` (bits = level x this x (area index + 1)), `stat_step = 0.005`,
  `[stats] mining = ["ore_yield", "rich_chance", ...]` (one cycle per skill, using stats the engines already read:
  fishing bite_speed/rare_luck/double_hook, foraging good_chop/double_chop/drop_luck, farming crop_yield/seed_back/drop_luck,
  mining ore_yield/rich_chance/drop_luck, combat: its own stats, picked from combat.toml when building),
  `[[milestone]] every = 5 / at = [25, 50, 75] / at = [100]` with `items`, `bits`, `part = true`. Registry model + loader check
  (stats are known stat names, items exist). TODO(balance) on every number.
- **Rules** `cococap/services/levels.py` (no Discord):
  - `level_stats(skill, level)` -> {stat: amount}: the sum of the cycle up to `level` (pure, from the level, nothing saved), merged
    into `equipment.equipped_stats` next to mastery (one line there).
  - `grant(user, skill, old, new)` -> `LevelReward` (bits, stats gained, items, parts, unlocks): pays bits and items for every level
    in (old, new], once. Idempotent by a stat `levelreward_<skill>` = highest level paid, so a crash or a double check never pays twice.
  - `unlocks_between(user, skill, old, new)`: the gates (`[[gate]]`) whose `skill`/`level` fall in that range, plus features with a
    skill level gate (shipments, quests, pots, radar, reactor...) read from their configs: one list of (name, where to find it).
    Area arrivals keep their own arrival_text; gates that open on arrival are named there too.
- **Screen**: the navigator already notices level changes after each click (`ui/levelup.py: collect/check`). Instead of a line +
  popup it opens a **Level up!** screen (one per click, all skills that rose, pet included) with: old -> new level, xp bar, bits,
  each stat line ("+0.5% rare luck (now +3.0%)"), items/parts, and a "New!" block for unlocks. Continue goes back to where you were.
  The automatic public popup is gone: the screen has a Share button (like rare finds) that posts one line per skill.
- **Smithing** (light skill, its own xp): included if it has level-ups; same rewards, its own stat cycle (quality shift).
- Old players: no back-pay (the owner may reset the live DB). `levelreward_<skill>` starts at the current level for anyone above 1.

## Steps
1. Config + model + loader check + `services/levels.py` (stats, grant, unlocks) + tests (bits/stat per level, milestones once,
   no double pay, stats reach equipped_stats, unlock list for fishing 5 names combat).
2. Level-up screen in `ui/levelup.py`/`nav.py`, result screens drop their level-up line; tests in `tests/test_hub.py` style.
3. Docs: DESIGN.md section "Level rewards", STATUS line; balance check with `scripts/balance.py` (bits per level vs income).

## Open (ask while building)
- Exact stat cycles per skill (first guesses above) and combat's stats.
- What level 100 gives.

## Built
- `configs/levels.toml` + `LevelRules` (registry `levels`), `services/levels.py` (`level_stats`, `level_bits`, `grant`, `feature_levels`).
- Level stats join `equipment.equipped_stats` (gathering skills) and `combat.build_player` (combat).
- `nav.LevelUpScreen` opens after any click that raised a level (skills and the active pet): level, bits, stats with totals,
  items, parts, mastery points, "New!" unlocks; Continue shows the page the click led to; Share posts it. Mastery points show.
- Tests: `tests/test_levels.py`, `tests/test_levelup.py`. Tests skip rewards and the screen by default (`_quiet_levelups`);
  mark `@pytest.mark.levelups` for the real thing.
- Not done: smithing (a light skill with its own xp) has no level rewards yet.
