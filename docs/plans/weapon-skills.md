Status: OWNER WORKSHEET (2026-11-22). The owner designs most class skills here; Claude reads it and builds them (`configs/combat.toml`, engine hooks, tests). Nothing is built from it yet.

# Weapon skill pools (edit me)

## How to use this
- Each weapon type has a pool of about 8 skills. Class level unlocks them (the **Class lvl** column) and the player slots 4. The first row is the type's **basic** (no cooldown, class lvl 0).
  Types in the same class SHARE basics where you want: copy the same skill name into both types (e.g. all bows share Quick Shot; crossbows get their own weaker multi-hit basic).
- Skills 3 and 4 of the starting set usually depend on the type. Dropped chase weapons will have their own sets (a later section).
- Fill or change any cell. Leave a row blank to cut it. Write `NEW` in Effects for a kind of effect the engine doesn't have yet and describe it in "What it does": I'll build it.
- Elements are NOT written on skills here: they come from the weapon parts and the player picks which 2 of the 4 skills get imbued (`weapon-elements.md`).
  Say if a skill should be a good imbue target (an AOE with a long cooldown vs. a spammable single hit).
- The 4 sword / bow / staff / shield rows are today's skills, pre-filled as a starting point. Staff is pre-filled with today's wizard skills; their elements (frost bolt, fireball...) will move onto the part elements, so today's elemental spells become plain ones.

## What the engine can do today
- **Target**: enemy, all enemies, self, ally. **Power**: a multiplier on your attack (1.0 = a normal hit). **Cooldown**: turns before reuse. **Cost / Gain**: spend or build your class resource (rage, focus, mana, guard).
- **Effects** (each with turns and a value): attack_up / attack_down, defense_up / defense_down, speed_up / speed_down, stun, bleed, burn, chill, empower (next hit harder), reveal, taunt, counter, reflect, shield, meter (turn-meter push).
- A skill can have several effects. Anything else is `NEW`.
- Resources: **rage** (builds on hits and when you are hit; finishers spend it), **focus** (builds each unhurt turn; every point is crit chance), **mana** (full at start, refills each turn), **guard** (builds when hit).

## Melee (resource: rage)

### Sword

Identity (your words): ______

| # | Skill name | Class lvl | Target | Power | Cooldown | Cost / Gain | Effects | What it does |
|---|---|---|---|---|---|---|---|---|
| 1 | Slash | 0 | enemy | 1.0 | - | gain 10 |  | Basic. Builds rage. |
| 2 | Cleave | 0 | all enemies | 0.7 | 3 | gain 10 |  | Hit everyone for less. |
| 3 | Guard Stance | 0 | self | - | 2 | gain 15 | defense_up x2, 2 turns |  |
| 4 | Berserk | 0 | self | - | - | cost 100 | attack_up 0.5, defense_up 3.0, 3 turns | Spends a full rage bar. |
| 5 | Expose | 0 | enemy | 1.0 | 3 | gain 10 | defense_down 0.5, 3 turns |  |
| 6 | Guard Break | 6 | enemy | 1.3 | 4 | gain 15 | defense_down 0.5, 2 turns |  |
| 7 | Quick Step | 10 | self | - | 4 |  | speed_up 0.3, meter 0.3 |  |
| 8 | Rampage | 15 | enemy | 2.2 | 2 | cost 50 |  | Furious finisher. |

Notes: 

### Axe

Identity (your words): ______

| # | Skill name | Class lvl | Target | Power | Cooldown | Cost / Gain | Effects | What it does |
|---|---|---|---|---|---|---|---|---|
| 1 |  |  |  |  |  |  |  |  |
| 2 |  |  |  |  |  |  |  |  |
| 3 |  |  |  |  |  |  |  |  |
| 4 |  |  |  |  |  |  |  |  |
| 5 |  |  |  |  |  |  |  |  |
| 6 |  |  |  |  |  |  |  |  |
| 7 |  |  |  |  |  |  |  |  |
| 8 |  |  |  |  |  |  |  |  |

Notes: 

### Daggers

Identity (your words): ______

| # | Skill name | Class lvl | Target | Power | Cooldown | Cost / Gain | Effects | What it does |
|---|---|---|---|---|---|---|---|---|
| 1 |  |  |  |  |  |  |  |  |
| 2 |  |  |  |  |  |  |  |  |
| 3 |  |  |  |  |  |  |  |  |
| 4 |  |  |  |  |  |  |  |  |
| 5 |  |  |  |  |  |  |  |  |
| 6 |  |  |  |  |  |  |  |  |
| 7 |  |  |  |  |  |  |  |  |
| 8 |  |  |  |  |  |  |  |  |

Notes: 

## Archer (resource: focus)

### Bow

Identity (your words): ______

| # | Skill name | Class lvl | Target | Power | Cooldown | Cost / Gain | Effects | What it does |
|---|---|---|---|---|---|---|---|---|
| 1 | Quick Shot | 0 | enemy | 1.0 | - | gain 5 |  | Basic. Builds focus. |
| 2 | Aim | 0 | self | - | 3 | gain 20 | speed_up 0.2, empower 1.3 | Next hit lands harder. |
| 3 | Power Shot | 0 | enemy | 1.9 | 2 | cost 40 |  | Spends focus. |
| 4 | Volley | 0 | all enemies | 0.6 | 3 | cost 20 |  |  |
| 5 | Quick Step | 14 | self | - | 4 |  | speed_up 0.3, meter 0.3 |  |
| 6 |  |  |  |  |  |  |  |  |
| 7 |  |  |  |  |  |  |  |  |
| 8 |  |  |  |  |  |  |  |  |

Notes: 

### Crossbow

Identity (your words): ______

| # | Skill name | Class lvl | Target | Power | Cooldown | Cost / Gain | Effects | What it does |
|---|---|---|---|---|---|---|---|---|
| 1 |  |  |  |  |  |  |  |  |
| 2 |  |  |  |  |  |  |  |  |
| 3 |  |  |  |  |  |  |  |  |
| 4 |  |  |  |  |  |  |  |  |
| 5 |  |  |  |  |  |  |  |  |
| 6 |  |  |  |  |  |  |  |  |
| 7 |  |  |  |  |  |  |  |  |
| 8 |  |  |  |  |  |  |  |  |

Notes: 

### Sling

Identity (your words): ______

| # | Skill name | Class lvl | Target | Power | Cooldown | Cost / Gain | Effects | What it does |
|---|---|---|---|---|---|---|---|---|
| 1 |  |  |  |  |  |  |  |  |
| 2 |  |  |  |  |  |  |  |  |
| 3 |  |  |  |  |  |  |  |  |
| 4 |  |  |  |  |  |  |  |  |
| 5 |  |  |  |  |  |  |  |  |
| 6 |  |  |  |  |  |  |  |  |
| 7 |  |  |  |  |  |  |  |  |
| 8 |  |  |  |  |  |  |  |  |

Notes: 

## Wizard (resource: mana)

### Wand

Identity (your words): ______

| # | Skill name | Class lvl | Target | Power | Cooldown | Cost / Gain | Effects | What it does |
|---|---|---|---|---|---|---|---|---|
| 1 |  |  |  |  |  |  |  |  |
| 2 |  |  |  |  |  |  |  |  |
| 3 |  |  |  |  |  |  |  |  |
| 4 |  |  |  |  |  |  |  |  |
| 5 |  |  |  |  |  |  |  |  |
| 6 |  |  |  |  |  |  |  |  |
| 7 |  |  |  |  |  |  |  |  |
| 8 |  |  |  |  |  |  |  |  |

Notes: 

### Staff

Identity (your words): ______

| # | Skill name | Class lvl | Target | Power | Cooldown | Cost / Gain | Effects | What it does |
|---|---|---|---|---|---|---|---|---|
| 1 | Frost Bolt | 0 | enemy | 1.0 | - |  | chill 60%, 2 turns, 0.2 | (element frost) |
| 2 | Fireball | 0 | enemy | 1.2 | 2 | cost 20 | burn 3 turns, 0.3 | (element fire) |
| 3 | Chain Lightning | 6 | enemy | 1.1 | 2 | cost 30 | chains | (element storm) |
| 4 | Blizzard | 10 | all enemies | 0.5 | 3 | cost 40 | chill 80%, 2 turns, 0.3 | (element frost) |
| 5 | Meteor | 15 | enemy | 2.4 | 4 | cost 60 |  | (element fire) |
| 6 |  |  |  |  |  |  |  |  |
| 7 |  |  |  |  |  |  |  |  |
| 8 |  |  |  |  |  |  |  |  |

Notes: 

### Orb

Identity (your words): ______

| # | Skill name | Class lvl | Target | Power | Cooldown | Cost / Gain | Effects | What it does |
|---|---|---|---|---|---|---|---|---|
| 1 |  |  |  |  |  |  |  |  |
| 2 |  |  |  |  |  |  |  |  |
| 3 |  |  |  |  |  |  |  |  |
| 4 |  |  |  |  |  |  |  |  |
| 5 |  |  |  |  |  |  |  |  |
| 6 |  |  |  |  |  |  |  |  |
| 7 |  |  |  |  |  |  |  |  |
| 8 |  |  |  |  |  |  |  |  |

Notes: 

## Tank (resource: guard)

### Shield

Identity (your words): ______

| # | Skill name | Class lvl | Target | Power | Cooldown | Cost / Gain | Effects | What it does |
|---|---|---|---|---|---|---|---|---|
| 1 | Bash | 0 | enemy | 0.9 | - | gain 10 |  | Basic. Builds guard. |
| 2 | Brace | 0 | self | - | 3 | gain 20 | defense_up x3, 2 turns |  |
| 3 | Shield Wall | 6 | ally | - | 3 | cost 30 | shield 0.25 |  |
| 4 | Taunt | 10 | self | - | 3 | cost 20 | taunt 2 turns, reflect 0.3 |  |
| 5 | Retaliate | 14 | enemy | 1.2 | 3 | cost 40 | counter 0.6, 2 turns |  |
| 6 |  |  |  |  |  |  |  |  |
| 7 |  |  |  |  |  |  |  |  |
| 8 |  |  |  |  |  |  |  |  |

Notes: 

### Mace and board

Identity (your words): ______

| # | Skill name | Class lvl | Target | Power | Cooldown | Cost / Gain | Effects | What it does |
|---|---|---|---|---|---|---|---|---|
| 1 |  |  |  |  |  |  |  |  |
| 2 |  |  |  |  |  |  |  |  |
| 3 |  |  |  |  |  |  |  |  |
| 4 |  |  |  |  |  |  |  |  |
| 5 |  |  |  |  |  |  |  |  |
| 6 |  |  |  |  |  |  |  |  |
| 7 |  |  |  |  |  |  |  |  |
| 8 |  |  |  |  |  |  |  |  |

Notes: 

### Gauntlets

Identity (your words): ______

| # | Skill name | Class lvl | Target | Power | Cooldown | Cost / Gain | Effects | What it does |
|---|---|---|---|---|---|---|---|---|
| 1 |  |  |  |  |  |  |  |  |
| 2 |  |  |  |  |  |  |  |  |
| 3 |  |  |  |  |  |  |  |  |
| 4 |  |  |  |  |  |  |  |  |
| 5 |  |  |  |  |  |  |  |  |
| 6 |  |  |  |  |  |  |  |  |
| 7 |  |  |  |  |  |  |  |  |
| 8 |  |  |  |  |  |  |  |  |

Notes: 

## Chase weapons (dropped, named)

For each: name, class + type, where it drops, odds, its own skill set (4-8 skills, same columns), and what makes it special.

| Name | Type | Drops from | Odds | Skills / special |
|---|---|---|---|---|
|  |  |  |  |  |
