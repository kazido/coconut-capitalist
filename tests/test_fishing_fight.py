"""The app's fishing fight (cococap/services/fishing_fight.py): cast range, the server-judged bite, and the clamped fight report."""

from random import Random

import pytest

from cococap.registry import get_registry
from cococap.services import fishing as f
from cococap.services import fishing_fight as ff
from tests.test_fishing import DAY0, level_up, player, rod

REG = get_registry()
RULES = REG.fishing
FIGHT = RULES.fight
T0 = DAY0 + 100.0


def perfect(line: ff.Line, *, seconds: float | None = None) -> ff.Report:
    """A flawless fight for this line: every run steered the way it really went, no strain, fully reeled, not too fast."""
    c = line.cast
    steer = tuple("left" if c.wanted(i) == f.LEFT else "right" if c.wanted(i) == f.RIGHT else "" for i in range(c.progress, len(c.pattern)))
    return ff.Report(reeled=1.0, strain_peaks=0, seconds=ff.reel_seconds(c.fish, FIGHT) if seconds is None else seconds, steer=steer)


async def hooked(user, water="pond", power=1.0, seed=1, fish_id=None, monkeypatch=None):
    if fish_id:
        monkeypatch.setattr(f, "roll_fish", lambda *a, **k: REG.item(fish_id))
    line = await ff.cast(user, water, power, Random(seed), T0, REG)
    await ff.hook(user, line, line.cast.bite_at + 0.5)
    return line


def end_of(line: ff.Line) -> float:
    return line.hooked_at + ff.reel_seconds(line.cast.fish, FIGHT) + 1


# ---- range: power = distance --------------------------------------------------------------------------------
@pytest.mark.parametrize("water", [w.id for w in RULES.waters[:4]])
def test_a_cast_only_catches_fish_of_the_waters_table_that_are_in_reach(water):
    w = f.water_by_id(REG, water)
    for power in (0.0, 0.3, 0.6, 1.0):
        reach = ff.in_reach(w, power, FIGHT)
        assert set(reach) <= set(w.fish)
        for seed in range(300):
            cast = f.cast_line(rod(3), Random(seed), T0, REG, water=w, plain=True, reach=power + FIGHT.reach)
            assert cast.fish.id in reach, (power, cast.fish.id)


def test_far_casts_only_add_rarer_fish_and_a_full_cast_reaches_the_whole_table():
    w = f.water_by_id(REG, "pond")
    commonest = min(w.fish, key=lambda k: w.fish[k])
    reaches = [ff.in_reach(w, p, FIGHT) for p in (0.0, 0.25, 0.5, 0.75, 1.0)]
    for near, far in zip(reaches, reaches[1:], strict=False):
        assert set(near) <= set(far)
    assert all(commonest in r for r in reaches)
    assert set(reaches[-1]) == set(w.fish)
    assert len(reaches[0]) < len(reaches[-1])


def test_power_is_clamped():
    w = f.water_by_id(REG, "pond")
    assert ff.in_reach(w, 9.0, FIGHT) == ff.in_reach(w, 1.0, FIGHT)
    assert ff.in_reach(w, -3.0, FIGHT) == ff.in_reach(w, 0.0, FIGHT)


# ---- the bite, by the server's clock ------------------------------------------------------------------------------
async def test_the_apps_bite_comes_sooner_and_is_judged_by_the_server_clock(db):
    user = await player()
    line = await ff.cast(user, "pond", 1.0, Random(3), T0, REG)
    bot = f.cast_line(await f.rod_stats(user), Random(3), T0, REG, water=f.water_by_id(REG, "pond"), plain=True, reach=1.0 + FIGHT.reach)
    assert line.cast.bite_at - T0 == pytest.approx((bot.bite_at - T0) * FIGHT.wait_factor)
    with pytest.raises(f.FishingError):
        await ff.hook(user, line, T0)  # nothing is biting yet
    late = await ff.cast(user, "pond", 1.0, Random(4), T0, REG)
    with pytest.raises(f.FishingError):
        await ff.hook(user, late, late.cast.deadline + 1)
    assert late.done
    with pytest.raises(f.FishingError):
        await ff.settle(user, late, perfect(late), late.cast.deadline + 5, Random(1), REG)


# ---- the fight report ---------------------------------------------------------------------------------------------
async def test_a_good_fight_lands_exactly_the_fish_the_cast_rolled_and_only_once(db):
    user = await player()
    line = await hooked(user, seed=5)
    rolled = line.cast.fish.id
    before = await user.items()
    out = await ff.settle(user, line, perfect(line), end_of(line), Random(1), REG)
    assert out.caught and out.catch.fish.id == rolled
    after = await user.items()
    fish_gained = {k: after.get(k, 0) - before.get(k, 0) for k in after if REG.item(k).category == "fish" and after.get(k, 0) != before.get(k, 0)}
    assert fish_gained == {rolled: 1 + line.cast.extra_fish}
    assert not hasattr(ff.Report(), "fish")  # the report cannot name a fish
    with pytest.raises(f.FishingError):
        await ff.settle(user, line, perfect(line), end_of(line) + 1, Random(1), REG)
    assert await user.items() == after


async def snapped_pays_nothing(user, line, report, now):
    purse, items, skill = user.purse, await user.items(), await user.skill("fishing")
    out = await ff.settle(user, line, report, now, Random(1), REG)
    assert not out.caught and out.catch is None
    assert user.purse == purse and await user.items() == items
    after = await user.skill("fishing")
    assert after.xp == skill.xp and after.stats.fish_caught == skill.stats.fish_caught and after.streak == 0
    return out


async def test_a_snap_pays_nothing(db):
    user = await player()
    line = await hooked(user, seed=6)
    report = perfect(line)
    out = await snapped_pays_nothing(user, line, ff.Report(1.0, line.cast.slips_left + 1, report.seconds, report.steer), end_of(line))
    assert out.reason == "snapped"


async def test_a_wrong_steer_spends_slack_like_a_wrong_arrow(db, monkeypatch):
    user = await player()  # a starter rod forgives nothing
    line = await hooked(user, fish_id="fish_cod", monkeypatch=monkeypatch)
    assert line.cast.slips_left == 0
    good = perfect(line)
    first = next(i for i, s in enumerate(good.steer) if s)
    wrong = list(good.steer)
    wrong[first] = "right" if wrong[first] == "left" else "left"
    out = await snapped_pays_nothing(user, line, ff.Report(1.0, 0, good.seconds, tuple(wrong)), end_of(line))
    assert out.reason == "snapped"


async def test_a_missing_steer_counts_as_a_wrong_one(db, monkeypatch):
    user = await player()
    line = await hooked(user, fish_id="fish_cod", monkeypatch=monkeypatch)
    out = await snapped_pays_nothing(user, line, ff.Report(1.0, 0, perfect(line).seconds, ()), end_of(line))
    assert out.reason == "snapped"


async def test_an_instant_fight_is_a_snap_and_the_time_is_the_servers(db, monkeypatch):
    user = await player()
    line = await hooked(user, fish_id="fish_cod", monkeypatch=monkeypatch)
    # it claims a long fight, but the server saw only one second since the hook
    out = await snapped_pays_nothing(user, line, perfect(line, seconds=999), line.hooked_at + 1)
    assert out.reason == "too_fast"


async def test_a_half_reeled_fish_is_not_landed(db, monkeypatch):
    user = await player()
    line = await hooked(user, fish_id="fish_cod", monkeypatch=monkeypatch)
    p = perfect(line)
    out = await snapped_pays_nothing(user, line, ff.Report(0.6, 0, p.seconds, p.steer), end_of(line))
    assert out.reason == "not_reeled"


def test_wild_numbers_are_clamped():
    line = ff.Line(f.Cast(REG.item("fish_cod"), T0, T0 + 6, [f.LEFT, f.RIGHT, f.LEFT], 0, hooked=True), 1.0, hooked_at=T0)
    r = ff.clamp(ff.Report(reeled=7, strain_peaks=-4, seconds=float("nan"), steer=("left", "up", "right", "left", "left")), line, T0 + 3)
    assert (r.reeled, r.strain_peaks, r.seconds) == (1.0, 0, 0.0)
    assert r.steer == ("left", "", "right")
    assert ff.clamp(ff.Report(seconds=50), line, T0 + 3).seconds == 3


async def test_hidden_runs_go_into_the_field_notes_even_when_the_fish_gets_away(db, monkeypatch):
    user = await player()
    fish = next(i for i in f.fish_pool(REG) if i.rarity >= RULES.reel.mystery_from_rarity and i.reel)
    line = await hooked(user, water="pond", fish_id=fish.id, monkeypatch=monkeypatch)
    assert "hidden" in ff.runs(line.cast)
    p = perfect(line)
    out = await ff.settle(user, line, ff.Report(0.5, 0, p.seconds, p.steer), end_of(line), Random(1), REG)
    assert not out.caught and out.reveals
    assert (await user.skill("fishing")).notes.get(fish.id)


# ---- what a catch still counts --------------------------------------------------------------------------------------
async def test_records_and_quests_still_count_an_app_catch(db, monkeypatch):
    user = await player()
    await level_up(user)
    daily = next(q for q in await f.quests(user, T0, REG) if q.kind == "daily")
    line = await hooked(user, fish_id=daily.fish.id, monkeypatch=monkeypatch)
    out = await ff.settle(user, line, perfect(line), end_of(line), Random(1), REG)
    assert out.caught
    skill = await user.skill("fishing")
    assert skill.stats.fish_caught == 1
    assert skill.records.get(daily.fish.id, 0) == line.cast.size > 0
    quest = next(q for q in await f.quests(user, end_of(line) + 1, REG) if q.kind == "daily" and q.index == daily.index)
    assert quest.progress >= 1


async def test_the_fight_profile_sends_the_runs_but_not_what_a_hidden_run_is(db, monkeypatch):
    user = await player()
    fish = next(i for i in f.fish_pool(REG) if i.rarity >= RULES.reel.mystery_from_rarity and i.reel)
    line = await hooked(user, fish_id=fish.id, monkeypatch=monkeypatch)
    prof = ff.profile(line.cast, REG)
    assert set(prof.runs) <= {"left", "right", "tired", "hidden"} and "hidden" in prof.runs
    name, kind = ff.kind_of(fish, FIGHT)
    assert (prof.kind, prof.rise, prof.min_seconds) == (name, kind.rise, ff.reel_seconds(fish, FIGHT) * FIGHT.min_share)
