Status: OWNER WORKSHEET (2026-11-22). The owner designs most class skills in the CSV files below; Claude reads them and builds the skills (`configs/combat.toml`, engine hooks, tests). Nothing is built from them yet.

# Weapon skill pools: how to edit

The tables live in spreadsheets now (open in Sheets, Numbers or Excel; keep the header row):
- **`weapon-skills.csv`**: one row per skill slot. 12 weapon types x 8 slots, all drafted from your `weapon-types.csv` identities (Sword and Shield keep today's skills, Bow keeps its first five). `NEW` marks effects the engine doesn't have yet. Tweak freely.
- **`weapon-types.csv`**: one row per weapon type: its identity in your words, plus notes.
- **`chase-weapons.csv`**: dropped, named weapons: 18 drafted (tier 2 to 8, early ones from the first zones), each with a few unique skills and a quirk.

## Rules
- Each type has a pool of 8 skills and the player slots 4. Slot 1 is the type's **basic** (no cooldown).
- **Skills unlock by WEAPON TIER** (**Weapon tier** column), not only class level: slots 1-4 are the starter four (T1), slot 5 unlocks at T3, slot 6 at T5, slot 7 at T7, slot 8 at T8.
  So a T3 weapon has 1 extra skill and a T7 weapon has 3. The **Class lvl** column is a suggested extra gate; clear it if tier alone should decide.
  Dropped chase weapons follow the same idea: the lower the tier, the fewer unique skills (see `chase-weapons.csv`).
  Types in a class can SHARE basics: type the same skill name and numbers in both types (e.g. all bows share Quick Shot; crossbows get a weaker multi-hit basic).
- Slots 3 and 4 of the starting set usually depend on the type. Dropped chase weapons have their own sets.
- Leave a row blank to cut it. Write `NEW` in **Effects** for something the engine can't do yet and describe it in **What it does**: I'll build it.
- Elements are NOT written on skills: a weapon's elements apply to every attack (`weapon-elements.md`). So today's Frost Bolt / Fireball / Blizzard / Meteor in the Staff rows are plain spells once elements come from the weapon.
- The Class page will show a small emoji next to each skill for its kind (single target, multi-hit, AOE, self buff, heal, ...); say in "What it does" if a skill's kind isn't obvious.

## What the engine can do today
- **Target**: enemy, all enemies, self, ally. **Power**: a multiplier on your attack (1.0 = a normal hit). **Cooldown**: turns before you can reuse it. **Cost / Gain**: spend or build your class resource.
- **Effects** (each with turns and a value): attack_up / attack_down, defense_up / defense_down, speed_up / speed_down, stun, bleed, burn, chill, empower (next hit harder), reveal, taunt, counter, reflect, shield, meter (turn-meter push). A skill can have several. Anything else is `NEW`.
- **Resources**: **rage** (builds on hits and when you are hit; finishers spend it), **focus** (builds each unhurt turn; every point is crit chance), **mana** (full at start, refills each turn), **guard** (builds when hit).
