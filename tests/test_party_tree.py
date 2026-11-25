import asyncio
from random import Random

import pytest

from cococap.registry import get_registry
from cococap.services import foraging as f
from cococap.services import party_tree as pt
from cococap.services.equipment import equip
from cococap.services.party import Party
from cococap.user import User

REG = get_registry()
RULES = REG.foraging


@pytest.fixture(autouse=True)
def chopping_pays_bits():
    """Chopping itself pays no bits in the shipped data, but the rules for sharing a tree's pay still work on them: these tests turn it on so bits can stand for the pay."""
    old = RULES.bits_per_hp
    RULES.__dict__["bits_per_hp"] = 60
    yield
    RULES.__dict__["bits_per_hp"] = old
P = RULES.party_tree
T0 = 1_000_000.0


async def player(user_id, level=None, axe=True):
    user = await User.get(user_id)
    if level:
        await user.add_xp("foraging", User.level_to_xp(level) + 1)
    if axe:
        inst = await user.give_instance("tool_axe_starter")
        await equip(user, "foraging", inst.id)
    return user


async def team(size=3, **kw):
    users = [await player(i, **kw) for i in range(1, size + 1)]
    party = await Party.create(1)
    for i in range(2, size + 1):
        await party.add_member(i)
    return users


# ---- the rules -----------------------------------------------------------------------------------------------------------------------
def test_a_party_tree_pays_a_little_better_than_the_community_tree_for_the_same_work():
    chops = {1: 400, 2: 300, 3: 300}
    args = (1000, True, chops)
    community = f.community_shares(*args, RULES, Random(1), REG, 1)
    party = f.community_shares(*args, pt.party_rules(RULES), Random(1), REG, 1)
    assert sum(s.bits for s in party.values()) > sum(s.bits for s in community.values())
    assert sum(s.bits for s in party.values()) < 1.6 * sum(s.bits for s in community.values())  # "a little" better


def test_the_group_bonus_grows_with_each_member_who_did_their_share_up_to_a_cap():
    def bits(n):
        chops = {i: 1000 // n for i in range(n)}
        return sum(s.bits for s in f.community_shares(1000, True, chops, pt.party_rules(RULES), Random(1), REG, 1).values())

    totals = [bits(n) for n in (1, 2, 3, 4, 5, 6, 8)]
    assert totals == sorted(totals) and totals[-1] > totals[0]
    assert bits(8) / bits(1) <= 1 + P.max_group_bonus + 0.01  # capped


def test_trees_get_bigger_with_the_party():
    assert pt.tree_hp(3, 4, RULES) == pytest.approx(2 * pt.tree_hp(3, 2, RULES), abs=2)
    assert pt.tree_hp(5, 3, RULES) > pt.tree_hp(2, 3, RULES)


# ---- starting one ---------------------------------------------------------------------------------------------------------------------
async def test_you_need_a_party_of_two_and_an_axe_to_start(db):
    solo = await player(1)
    with pytest.raises(pt.PartyTreeError, match="party of two or more"):
        await pt.start(solo, 1, T0, REG)
    await Party.create(1)
    with pytest.raises(pt.PartyTreeError, match="party of two or more"):
        await pt.start(solo, 1, T0, REG)  # a party of one is not enough
    assert await pt.view(solo, T0, REG) is None


async def test_the_zone_is_limited_by_the_member_who_has_unlocked_the_least(db):
    boss = await player(1, level=f.zone_level(5, RULES))
    await player(2, level=f.zone_level(2, RULES))
    party = await Party.create(1)
    await party.add_member(2)
    assert await pt.unlocked_zone(party, REG) == 2
    with pytest.raises(pt.PartyTreeError, match="up to forest 2"):
        await pt.start(boss, 3, T0, REG)
    started = await pt.start(boss, 2, T0, REG)
    assert started.zone == 2 and started.standing and started.max_hp == pt.tree_hp(2, 2, RULES)


async def test_one_tree_at_a_time_and_a_new_one_after_it_ends(db):
    one, _, _ = await team(3)
    tree = await pt.start(one, 1, T0, REG)
    assert tree.number == 1 and tree.max_hp == pt.tree_hp(1, 3, RULES)
    with pytest.raises(pt.PartyTreeError, match="already has a tree"):
        await pt.start(one, 1, T0 + 10, REG)
    after = T0 + P.open_minutes * 60 + 1
    assert (await pt.view(one, after, REG)).status == "expired"
    again = await pt.start(one, 1, after, REG)
    assert again.number == 2 and again.standing


async def test_without_an_axe_you_cannot_start_a_tree(db):
    await player(1, axe=False)
    await player(2)
    party = await Party.create(1)
    await party.add_member(2)
    with pytest.raises(f.ForagingError, match="need an axe"):
        await pt.start(await User.get(1), 1, T0, REG)
    assert party


# ---- chopping together ---------------------------------------------------------------------------------------------------------------


# ---- rewards -------------------------------------------------------------------------------------------------------------------------------


# ---- the screens -------------------------------------------------------------------------------------------------------------------------------


# ---- a teammate fells the tree while your panel is old ----------------------------------------------------------------------------------------


# ---- tree species ----------------------------------------------------------------------------------------------------------------------
