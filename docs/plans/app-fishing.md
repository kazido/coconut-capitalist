Status: BUILT, OWNER TO PLAY-TEST (2026-11-25). Phase 1 fishing agent's design note (brief: `app-phase1-briefs.md` section 1).

**Owner's answers (2026-11-25):** far casts only ADD rarer fish (never drop commons); A/D steering yes (first drafts are fine, they
will change later); a catch stays ~15-20 s and must be engaging, not waiting (so the app's bite wait is short and the fight carries
the time); bosses later (the app rolls no bosses and, for now, no chests); Book, Records and Radar setup stay in the bot; the bot's
fishing is left as it is.

# App fishing: cast, bite, fight

## What the player sees
A side-on Phaser scene: the angler on a jetty at the left, the chosen water to the right (tinted by its area token), the sky, a rod.
A side panel (Preact, not canvas) has the water picker, the radar switch, today's quests and the last catch.
1. **Cast.** Hold `Space`: a power meter fills and swings back (ping-pong, ~1.2 s a sweep), so a full cast is a timing skill, not a
   free max. Release: the bobber flies to that distance. Distance marks on the water show which fish live where ("near: Cod, Herring
   · far: Catfish, Salmon, Pufferfish"), so power is a choice.
2. **Wait.** The bobber bobs; small fake nibbles (cosmetic). The panel shows "a bite in about 17 s" as today.
3. **Bite.** A splash, the bobber dips, a "!" pops. Press `Space` within the bite window (6 s + 3 s grace, from the config).
4. **Fight.** The fish is named on the line (name, rarity, size hidden until landed). Two things at once:
   - **Tension bar:** hold `Space` to reel (line comes in, tension rises), release to let it ease. Tension in the red zone for too long is
     a **strain peak**; one peak more than your rod's slack snaps the line. Reel progress is a second bar ("12 m to go").
   - **Runs:** every few seconds the fish runs left or right (a wake and an arrow over it); press `A` or `D` to steer against it. These
     runs ARE today's reel steps (`build_reel`): an uncommon+ fish has **tired** moments (today's 🌀 Reel break: tension drops, reel
     hard), a super-rare+ fish makes **hidden runs** in a burst of spray (today's ❓): its direction follows the fish's tell, and what
     it really was is shown after, into the field notes. A wrong steer costs one slack, exactly as a wrong arrow does now.
   - Behaviour from data: **darters** (short fast runs, tension spikes), **sulkers** (long heavy pulls, slow tension), **runners**
     (long runs that take line back out). A table in `configs/fishing.toml [fight]` by fish id, with a default by rarity.
5. **Landed / snapped.** Landed: the catch card (Phase 0 motion kit: popIn, floatUp "+46 xp", glowPulse for T5+), records, quests,
   extras, the Quick cast offer (Double Hook) with `Q`. Snapped: the line whips back, "It got away", nothing paid. `Space` casts again.

**Keys:** `Space` charge/cast, hook, reel (hold) · `A`/`D` (or arrows) steer · `Q` quick cast · `W` water picker · `R` radar on/off ·
`Esc` pause (SceneFrame) · `?` how-to. All through `useKeys`; shown in the SceneFrame keys corner.

**Bosses** (1 in 80, unchanged odds) get their twists as fight moves: **Mirror** flips `A`/`D`; **Reverse** reels backwards (release to
reel, hold to ease); **Shuffle** swaps which key steers which way at random moments, with the swap shown on screen; **Fog** hides the
tension bar (only the rod's bend and a creak cue are left, both plain sprites, not a shader); **Wild** makes three hidden runs coin flips.
**Chests** (hallucinations) show the 4 digits flashing on the water for 8 s; a hooked chest opens a "type the numbers" dialog (3 tries).

## Server: what is rolled, what is reported
- `POST /fishing/cast {water, power}` (power clamped 0..1). The service rolls **one** fish from the water's table restricted to the
  fish in range at that distance (see "Range"), plus everything `cast_line` rolls today (size, extra fish, chest, boss, bite time, the
  reel steps, radar battery use). Returns: `bite_in` (seconds), the fight profile (`behaviour`, `slack`, `min_seconds`, tension rates,
  the **runs** as left/right/tired/hidden: the truth behind a hidden run is NOT sent), boss name + twists, chest flag. The fish's name
  is sent only on hook (as today: you see it once the line is up).
- `POST /fishing/hook` (no body): server clock checks the bite window + grace. Too early: an error; too late: escaped. (One small
  extra endpoint beyond the brief: the bite reaction must be judged by the server's clock, not reported.)
- `POST /fishing/land {reeled, strain_peaks, seconds, steer}`: `reeled` 0..1, `strain_peaks` an int >= 0, `seconds` the fight's length,
  `steer` the direction pressed at each run (L/R, or empty for a tired step). The server clamps each, then decides:
  - `seconds` is replaced by `min(seconds, server time since hook)`; below the profile's `min_seconds` it is a snap (no instant fights).
  - `steer` is replayed through the existing `Cast.press` (mirror/reverse applied server-side), so wrong steers spend slack and hidden runs
    feed `reveals` / field notes as today. `strain_peaks` spend slack too.
  - Caught iff `reeled >= 1`, slack never went below zero and the time rule holds. Caught: the existing `land()` (or `defeat_boss` /
    the chest flow) pays it. Otherwise: escaped, `lose_streak`, nothing paid.
  - The fish is the one in the server's `Cast` for that player; the report has no fish field, so it can never land another fish, and a
    second `land` for the same cast is refused (`settled`). Honest limit: a hacked client can always report a perfect fight for the
    fish it was given; it can only ever get what the server rolled, never faster than `min_seconds`.
- The `Cast` lives in memory per player in `api/fishing.py`, like the mine's run. `GET /fishing/state` returns it after a reload.

## Range (power = distance)
Each fish in a water gets a **distance** from its place in that water's odds table (commonest nearest, rarest farthest, spread 0..1),
A cast at power `p` reaches every fish with distance <= `p + reach` (`[fight] reach`). Far only ADDS the rarer fish: the commonest
is always in range and is the catch-all, odds keep the table's 1-in-N, and a full cast is exactly today's table (so the bot's balance
and the income guard are unchanged at full power).

## Service changes (`cococap/services/fishing.py` and a new `fishing_fight.py`)
- `in_range(water, power, rules)` and `roll_fish(..., power=None)` (None = today's whole table, so the bot is unchanged).
- `fishing_fight.py`: `profile(cast, rules)` (behaviour, tension numbers, `min_seconds` from rarity and runs) and
  `settle(cast, report, now)` (the clamping and the decision above; it calls `Cast.press` and the existing `land`/`defeat_boss`).
- Registry: a small `FightRules` model (`[fight]` in fishing.toml: behaviours, distance, reach, tension, min seconds per run).
- `Cast` gains `power` and `hooked_at` (defaults, so the bot's casts are unchanged).

## What carries over
Tells and field notes (hidden runs = ❓), bosses and twists, chests, radar (chase + batteries at the cast), quests, records, the
community book/goals, Hot Streak, slack bonus (unused slack still pays), Double Hook Quick cast, extras/parts/accessories/pets: all
through the existing `land()`. Party boss fights: not in the app yet (a party boss hooked in the app is fought solo; see questions).
The collection book, Records and Radar setup pages stay bot-only for now; the app shows quests and radar on/off only.

## Does the bot break?
No. Every change is additive with defaults that keep today's behaviour; `screens/fish.py` keeps its arrow reel. Bot tests must pass.

## Tests
`tests/test_fishing_fight.py`: cast range picks only fish of the water's table in range (every power, many seeds); a land report can
never land a fish the cast did not roll (no fish field; a second land refused; another player's cast untouched); a snap pays nothing
(no item, no xp, no bits, streak lost); too-fast or out-of-range numbers are clamped; mirror/reverse steering is judged like the bot's;
hidden runs feed field notes. `tests/test_api_fishing.py`: cast -> hook -> land through the API counts records and quests.

## Open questions for the owner
1. **Range:** OK that a far cast drops the commonest fish (so it is a real trade), or should far only ADD rarer fish?
2. **Steering:** OK to add `A`/`D` steering against runs (this is how tells, ❓ and Mirror/Shuffle keep meaning something), or tension only?
3. **Pace:** today a catch is ~15-20 s. Aim for the same with the fight (~5-10 s of fight), or longer and pay more per catch?
4. **Party bosses** in the app: solo for now (pays the solo reward), or skip bosses in the app until parties come to it?
5. **Book / Records / Radar targets** pages: leave them in the bot for now (my plan), or build them in the app in this pass?

## Built (2026-11-25)
- Service `cococap/services/fishing_fight.py` (+ `fish_distances` / `reach` in `fishing.py`, `[fight]` in `configs/fishing.toml`,
  `FightRules` in the registry); API `cococap/api/fishing.py` (`/fishing/waters`, `/line`, `/cast`, `/hook`, `/land`);
  scene `app/src/scenes/fishing/` + `app/src/pages/Fishing.tsx`; route `#/fishing`, and fishing's `page` in `skills.ts`.
- Tests: `tests/test_fishing_fight.py`, `tests/test_api_fishing.py` (the bot's fishing tests still pass).
- `ui/keys.tsx` gained an optional `up` on a binding (key released; also on window blur), for holding Space. Additive.
- Not as first written: no `[fight.distance]` override (distance is always the place in the table); bosses and chests are off in the
  app (`cast_line(plain=True)`); the app has no radar switch (`R`), only its status.

## What is left
- Owner play-test, then tune `[fight]` (all `TODO(balance)`): wait share, reel seconds, tension per kind, run length.
- Fish in the bite while the scene is paused still count down on the server (pausing at a bite can lose it).
- A hidden run's direction is judged only when the fight ends, so a wrong guess can snap a line that looked safe: show it sooner?
- Bosses with their twists as fight moves, chests (the type-the-numbers dialog), party bosses.
- Book, Records, Radar setup pages in the app; art for the angler/rod/fish (shapes for now); sound.
- Timing a bite out without pressing anything does not end the Hot Streak on the server (only a late press does), unlike Discord.
