"""The app's fishing: charge a cast, hook the bite, then a tension fight with runs to steer (docs/plans/app-fishing.md).

The skill-check rule: the server rolls everything when the line goes in (`cast_line`: the fish, its size, the reel steps that become
the fish's runs); the app plays the fight and reports plain numbers (`Report`); `settle` clamps them and decides caught or snapped.
A caught fish is paid by `fishing.land`, so records, quests, field notes, the community and every extra work as on Discord.
The report names no fish, so it can only ever land the one this cast rolled, and only once. No bosses or chests in the app yet.
"""

import random
import time
from dataclasses import dataclass, field

from cococap.registry import Item, Registry, get_registry
from cococap.registry.models import FightKind, FightRules, WaterRules
from cococap.services import fishing, pets
from cococap.services.fishing import LEFT, MYSTERY, REEL, RIGHT, Cast, Catch, FishingError
from cococap.user import User

# What each reel step is in the fight. A hidden run's truth (the fish's tell) is never sent before the fight is settled.
RUN_OF = {LEFT: "left", RIGHT: "right", REEL: "tired", MYSTERY: "hidden"}
ARROW_OF = {"left": LEFT, "right": RIGHT}


@dataclass
class Line:
    """One app cast, from the throw to the result (the API keeps the player's current one)."""

    cast: Cast
    power: float  # 0..1, how far it was thrown
    hooked_at: float | None = None  # server time the bite was pulled up
    done: bool = False  # settled (caught, snapped or got away): nothing more can happen to it
    offer_until: float | None = None  # a Double Hook offer: a Quick cast is free until then


@dataclass(frozen=True)
class Report:
    """What the app says happened in the fight: plain numbers, clamped by `clamp` before anything reads them."""

    reeled: float = 0.0  # 0..1, how much of the line was reeled in
    strain_peaks: int = 0  # times the tension hit the red
    seconds: float = 0.0  # how long the fight took
    steer: tuple[str, ...] = ()  # the direction pressed for each run ("left" | "right" | "" for none), from the first unplayed run


@dataclass(frozen=True)
class Outcome:
    caught: bool
    reason: str = ""  # why it was lost: "snapped" (more strain or wrong runs than the rod forgives), "too_fast", "not_reeled", "escaped"
    catch: Catch | None = None
    reveals: tuple[tuple[str, str, str], ...] = ()  # what each hidden run really was
    quick_seconds: float | None = None  # a Double Hook offer, if one came up


def rules_of(registry: Registry | None = None) -> FightRules:
    return (registry or get_registry()).fishing.fight


def in_reach(water: WaterRules, power: float, rules: FightRules) -> list[str]:
    """The fish a cast at this power can catch, commonest first (far casts only ADD the rarer fish)."""
    reach = _clamp(power) + rules.reach
    far = fishing.fish_distances(water)
    return [fish_id for fish_id, d in sorted(far.items(), key=lambda kv: kv[1]) if d <= reach + 1e-9]


def kind_of(fish: Item, rules: FightRules) -> tuple[str, FightKind]:
    name = rules.fish.get(fish.id, rules.default)
    return name, rules.kinds[name]


def reel_seconds(fish: Item, rules: FightRules) -> float:
    """Seconds of steady reeling a fish takes to land."""
    return rules.reel_base + rules.reel_per_rarity * max(0, fish.rarity - 1)


def min_seconds(fish: Item, rules: FightRules) -> float:
    """A fight can't be shorter than this: a report under it is a snap (no instant fights)."""
    return reel_seconds(fish, rules) * rules.min_share


def runs(cast: Cast) -> list[str]:
    """The runs still to come (Auto-Reel may already have played the first few when the line came up)."""
    return [RUN_OF[step] for step in cast.pattern[cast.progress:]]


def _clamp(x: float, low: float = 0.0, high: float = 1.0) -> float:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return low
    return low if x != x else min(high, max(low, x))  # (NaN counts as nothing)


def clamp(report: Report, line: Line, now: float) -> Report:
    """The report as the server believes it: every number in range, the time never longer than the server saw, one steer per run."""
    seconds = min(_clamp(report.seconds, 0.0, 10_000.0), max(0.0, now - (line.hooked_at or now)))
    left = len(line.cast.pattern) - line.cast.progress
    steer = tuple(s if s in ARROW_OF else "" for s in list(report.steer)[:left])
    steer += ("",) * (left - len(steer))
    return Report(reeled=_clamp(report.reeled), strain_peaks=max(0, min(1000, int(_clamp(report.strain_peaks, 0, 1000)))),
                  seconds=seconds, steer=steer)


async def cast(user: User, water_id: str | None, power: float, rng: random.Random, now: float | None = None,
               registry: Registry | None = None, *, previous: Line | None = None, quick: bool = False) -> Line:
    """Throw the line. Everything is rolled here, as on Discord, from the fish in reach of this throw; the app's bite comes sooner
    (`wait_factor`), so the time goes into the fight. ``quick`` takes a Double Hook offer of ``previous`` (already biting, plain fish)."""
    reg = registry or get_registry()
    rules = reg.fishing
    now = time.time() if now is None else now
    stats = await fishing.rod_stats(user, reg)
    pet = await pets.bonuses(user, reg)
    if quick:
        if previous is None or previous.offer_until is None or now > previous.offer_until + rules.bite.grace:
            raise FishingError("The quick cast has passed.")
        previous.offer_until = None
        return Line(fishing.quick_cast(stats, rng, now, previous.cast.water, reg, pet), power=1.0)
    waters = await fishing.open_waters(user, reg)
    if not waters:
        raise FishingError("No water is open to you here yet.")
    water = await fishing.require_water(user, water_id, reg) if water_id else waters[-1]
    power = _clamp(power)
    chase = await fishing.use_radar(user, water, reg)
    line = fishing.cast_line(stats, rng, now, reg, water=water, pet=pet, chase=chase or None, plain=True,
                             reach=power + rules.fight.reach)
    line.bite_at = now + (line.bite_at - now) * rules.fight.wait_factor
    line.expires_at = line.bite_at + rules.bite.window
    return Line(line, power=power)


async def hook(user: User, line: Line, now: float | None = None) -> None:
    """Pull up the line: judged by the server's clock (the bite window plus the quiet grace)."""
    now = time.time() if now is None else now
    if line.done:
        raise FishingError("That line is finished. Cast again.")
    if line.hooked_at is not None:
        return
    if line.cast.status(now) == "escaped":
        line.done = True
        await fishing.lose_streak(user)
        raise FishingError("Too slow: it got away.")
    line.cast.hook(now)  # (raises "Nothing is biting yet." before the bite)
    line.hooked_at = now


def judge(line: Line, report: Report) -> str:
    """Replay a clamped report against the cast and say how it ends: "" (caught) or why it was lost. Changes the cast: each run is
    pressed as the bot's arrows are (a wrong steer spends one slack, a hidden run is revealed for the field notes), then each strain
    peak spends one slack too."""
    rules = rules_of()
    c = line.cast
    t = (line.hooked_at or 0.0)
    gap = c.echo_window + 1.0  # presses far enough apart that none is taken for an echo
    for steer in report.steer:
        if c.progress >= len(c.pattern):
            break
        index = c.progress
        wanted = c.wanted(index)
        if c.pattern[index] == REEL:
            arrow = REEL  # a tired moment: nothing to steer
        else:
            arrow = ARROW_OF.get(steer) or (RIGHT if wanted == LEFT else LEFT)  # no steer is a wrong one
        t += gap
        if c.press(arrow, t) == "escaped":
            return "snapped"
    if report.strain_peaks > c.slips_left:
        c.slips_left = 0
        c.escaped = True
        return "snapped"
    c.slips_left -= report.strain_peaks
    if report.seconds < min_seconds(c.fish, rules):
        c.escaped = True
        return "too_fast"
    if report.reeled < 1.0 or c.progress < len(c.pattern):
        c.escaped = True
        return "not_reeled"
    return ""


async def settle(user: User, line: Line, report: Report, now: float | None = None, rng: random.Random | None = None,
                 registry: Registry | None = None) -> Outcome:
    """End the fight: clamp the report, judge it, and pay a catch through `fishing.land` (once). A lost fish pays nothing."""
    reg = registry or get_registry()
    now = time.time() if now is None else now
    rng = rng or random.Random()
    if line.hooked_at is None:
        raise FishingError("Pull up the line first!")
    if line.done:
        raise FishingError("That line is finished. Cast again.")
    line.done = True
    reason = judge(line, clamp(report, line, now))
    if reason:
        await fishing.note_tells(user, line.cast)
        await fishing.lose_streak(user)
        return Outcome(False, reason, reveals=tuple(line.cast.reveals))
    catch = await fishing.land(user, line.cast, reg, now, rng)
    offer = None if line.cast.quick else fishing.roll_double_hook(await fishing.rod_stats(user, reg), rng, reg.fishing)
    line.offer_until = now + offer if offer else None
    return Outcome(True, catch=catch, reveals=catch.reveals, quick_seconds=offer)


async def land_unfought(user: User, line: Line, now: float | None = None, rng: random.Random | None = None,
                        registry: Registry | None = None) -> Catch:
    """The world's quick catch (services/world.py): a plain fish hooked in its bite window comes straight in, no fight. Only a short,
    low-reach cast is ever landed this way (the world casts it), so the fight stays the way to the rarer fish."""
    if line.hooked_at is None or line.done:
        raise FishingError("Nothing is on the line.")
    line.done = True
    line.cast.progress = len(line.cast.pattern)  # no runs to play: it is reeled
    return await fishing.land(user, line.cast, registry or get_registry(), now, rng or random.Random())


@dataclass(frozen=True)
class Profile:
    """What the app needs to play the fight (sent when the line comes up)."""

    kind: str
    rise: float
    fall: float
    run_pull: float
    run_back: float
    runs: list[str] = field(default_factory=list)
    slack: int = 0
    reel_seconds: float = 0.0
    run_seconds: float = 0.0
    min_seconds: float = 0.0


def profile(cast: Cast, registry: Registry | None = None) -> Profile:
    rules = rules_of(registry)
    name, kind = kind_of(cast.fish, rules)
    return Profile(name, kind.rise, kind.fall, kind.run_pull, kind.run_back, runs(cast), cast.slips_left,
                   reel_seconds(cast.fish, rules), rules.run_seconds, min_seconds(cast.fish, rules))
