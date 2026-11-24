"""Named weapon parts (configs/named_weapons.toml): rare drops, the named tier, the Forge's named and set weapons, their skills and label.

Numbers are read from the registry, never hard-coded: the odds, the area's tiers, the skills and the names.
"""

import random

import pytest

from cococap.errors import GameRuleError
from cococap.registry import get_registry
from cococap.services import combat, community, forge, inventory, named_weapons, quests, smithing
from cococap.ui import flair
from cococap.user import User
from tests.test_forge import stand_in

REG = get_registry()
NAMED = REG.named_weapons.named
NIT = REG.smithing.extras.nit
SET_CORES = [n for n in NAMED if n.set and n.slot == "core"]
SINGLES = [n for n in NAMED if not n.set]


class Rigged(random.Random):
    """A seeded rng whose named drop roll (randrange) always lands: the drop happens (`hit=True`) or never does."""

    def __init__(self, hit: bool, seed: int = 0):
        super().__init__(seed)
        self.hit = hit
        self.odds_seen: list[int] = []

    def randrange(self, *args, **kwargs):
        self.odds_seen.append(args[0] if args else 0)
        return 0 if self.hit else 1


def best_normal_tier(area: int) -> int:
    """The area's best normal tier: the highest tier at least min_share of its drops (read from the registry)."""
    weights = REG.smithing.weights_for_area(area)
    total = sum(weights)
    return max(i + 1 for i, w in enumerate(weights) if w / total >= REG.named_weapons.min_share)


async def give(user: User, named_id: str) -> int:
    part = await named_weapons.give_part(user, REG.named_weapons.part(named_id), random.Random(0), REG)
    return part.id


async def normal(user: User, slot: str, tier: int) -> int:
    return (await user.give_instance(f"part_{slot}", rolled={"tier": tier})).id


async def stocked_user(db) -> User:
    user = await User.get(1)
    await user.add_item(NIT, 100_000)
    return user


def test_every_area_has_named_parts_and_the_late_areas_have_a_set():
    assert {n.area for n in NAMED} == {a for a in range(1, len(REG.areas.areas) + 1)}
    assert any(n.set for n in NAMED if n.area >= 4)


def test_every_named_part_drops_from_a_real_enemy_at_its_odds():
    for n in NAMED:
        assert n.drop.enemy in REG.enemies
        assert n in REG.named_weapons.drops_from(n.drop.enemy)
        assert n.drop.odds >= 1


async def test_a_kill_rolls_the_named_odds_and_gives_the_part_at_its_tier(db):
    user = await stocked_user(db)
    n = SINGLES[0]
    miss = Rigged(hit=False)
    assert await named_weapons.roll_drops(user, n.drop.enemy, miss, REG) == []
    assert n.drop.odds in miss.odds_seen  # the roll is 1 in the configured odds
    lines = await named_weapons.roll_drops(user, n.drop.enemy, Rigged(hit=True), REG)
    assert any(n.name in line for line in lines)
    parts = [i for i in await user.instances() if i.rolled.get("named") == n.id]
    assert len(parts) == 1
    assert parts[0].template_id == f"part_{n.slot}" and parts[0].rolled["tier"] == named_weapons.tier_of(n, REG)


def test_a_named_part_is_one_tier_above_its_area_best_normal_tier_and_capped():
    for n in NAMED:
        assert named_weapons.tier_of(n, REG) == min(8, best_normal_tier(n.area) + 1)


def test_a_named_part_beats_its_area_and_never_drops_below_the_next_area():
    by_area = sorted(NAMED, key=lambda n: n.area)
    for n in by_area:
        assert named_weapons.tier_of(n, REG) > best_normal_tier(n.area)
    for a, b in zip(by_area, by_area[1:], strict=False):
        if b.area > a.area:
            # Areas 6 and 7 both reach the tier cap, so the next area can only tie there.
            assert named_weapons.tier_of(a, REG) <= named_weapons.tier_of(b, REG)
    assert all(named_weapons.tier_of(n, REG) <= 8 for n in NAMED)


async def test_forging_a_named_part_makes_the_named_weapon_of_its_kind(db):
    user = await stocked_user(db)
    n = SINGLES[0]
    core = await give(user, n.id) if n.slot == "core" else await normal(user, "core", 2)
    binding = await give(user, n.id) if n.slot == "binding" else await normal(user, "binding", 2)
    weapon = await forge.forge_weapon(user, "wand" if n.kind != "wand" else "orb", core, binding, {}, random.Random(0), REG)
    assert REG.item(weapon.template_id).tool.kind == n.kind  # the named part's kind wins over the one picked
    assert named_weapons.weapon_name(weapon, REG) == n.weapon
    assert weapon.parts[n.slot]["named"] == n.id
    assert named_weapons.named_skills(weapon, REG) == list(n.skills)
    tier = named_weapons.tier_of(n, REG)
    assert inventory.instance_label(weapon).startswith(f"{tier}/") and inventory.instance_label(weapon).endswith(n.weapon)


async def test_a_matching_set_makes_the_set_weapon_with_one_more_tier_on_both_parts(db):
    user = await stocked_user(db)
    core_n = SET_CORES[0]
    bind_n = REG.named_weapons.part(core_n.set)
    core, binding = await give(user, core_n.id), await give(user, bind_n.id)
    weapon = await forge.forge_weapon(user, "sword", core, binding, {}, random.Random(0), REG)
    assert named_weapons.weapon_name(weapon, REG) == core_n.set_weapon
    base = named_weapons.tier_of(core_n, REG)
    assert all(weapon.parts[s]["tier"] == min(8, base + 1) for s in ("core", "binding"))
    assert set(named_weapons.named_skills(weapon, REG)) == {*core_n.skills, *bind_n.skills, core_n.set_skill}
    assert await user.item_quantity(NIT) == 100_000 - smithing.nit_cost([min(8, base + 1)] * 2, REG)


async def test_two_unrelated_named_parts_are_refused_and_nothing_is_used_up(db):
    user = await stocked_user(db)
    a = await give(user, "mummy_wrap")
    b = await give(user, "scorpion_barb")
    with pytest.raises(GameRuleError, match="matching set"):
        await forge.forge_weapon(user, "wand", a, b, {}, random.Random(0), REG)
    assert {a, b} <= {i.id for i in await user.instances()}


@pytest.mark.world
async def test_a_named_weapon_is_forged_at_the_forge_only(db):
    user = await stocked_user(db)
    n = SINGLES[0]
    core = await give(user, n.id) if n.slot == "core" else await normal(user, "core", 2)
    binding = await give(user, n.id) if n.slot == "binding" else await normal(user, "binding", 2)
    forge_area = REG.areas.gate("forge").area
    other = next(a for a in REG.areas.areas if a.id != forge_area)
    await stand_in(user, other.id)
    with pytest.raises(GameRuleError):
        await forge.forge_weapon(user, "sword", core, binding, {}, random.Random(0), REG)


async def test_the_named_skills_join_the_loadout_pool_from_tier_one(db):
    user = await stocked_user(db)
    n = SINGLES[0]
    core = await give(user, n.id) if n.slot == "core" else await normal(user, "core", 2)
    binding = await give(user, n.id) if n.slot == "binding" else await normal(user, "binding", 2)
    weapon = await forge.forge_weapon(user, "sword", core, binding, {}, random.Random(0), REG)
    skills = named_weapons.named_skills(weapon, REG)
    unlocked = combat.unlocked_skills(n.kind, 0, 1, REG, skills)
    assert set(skills) <= set(unlocked)
    assert not set(skills) & set(combat.unlocked_skills(n.kind, 0, 1, REG))


def test_a_named_part_label_shows_its_name_and_the_star():
    label = smithing.part_label("core", 4, named="Rusty Blade")
    assert label.startswith("★ Rusty Blade") and "T4" in label


def test_the_named_banner_announces_the_part_and_its_weapon():
    text = flair.named_banner("Rusty Blade", "Sanguine Sword")
    assert "Rusty Blade" in text and "Sanguine Sword" in text


async def test_the_heat_of_the_forge_quest_gives_its_named_part(db):
    quest = next(q for q in REG.quests.quests if q.reward.named)
    user = await stocked_user(db)
    chain = [q for q in REG.quests.quests if q.area == quest.area and q.chain == "story"]
    for earlier in chain[: chain.index(quest)]:  # the story steps before it are claimed first
        await community.update(f"quests:{user.id}", {"active": {}, "claimed": []}, lambda d, e=earlier: d["claimed"].append(e.id))
    await stand_in(user, quest.area)
    await quests.refresh(user, REG)  # the quest starts counting now
    await user.inc_stat("forged")
    status = await quests.claim(user, quest.id, REG, random.Random(0))
    assert status.part_line and REG.named_weapons.part(quest.reward.named).name in status.part_line
    parts = [i for i in await user.instances() if i.rolled.get("named") == quest.reward.named]
    assert len(parts) == 1
