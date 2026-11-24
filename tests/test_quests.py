"""Quests (configs/quests.toml, services/quests.py): data checks, baselines, order, claiming once, and the counters quests read."""

import asyncio
import random

import pytest

from cococap.errors import GameRuleError
from cococap.registry import get_registry
from cococap.services import community, quests
from cococap.user import User

REG = get_registry()
RULES = REG.quests
FIRST = RULES.quests[0]  # Slime Hill's first story quest: catch fish
AREAS = [a.id for a in REG.areas.areas]


async def reach(user: User, area_id: str, tier: int | None = None) -> None:
    """Put the player in `area_id` with every earlier area reached (and a ship, so tier goals can be checked)."""
    top = REG.areas.area_index(area_id)
    await community.update(f"ship:{user.id}", {"tier": 0, "current": 0, "highest": 0},
                           lambda d: d.update(highest=top, current=top, tier=top if tier is None else tier))


async def status_of(user: User, quest_id: str):
    quest = RULES.quest(quest_id)
    return next(s for s in await quests.status(user, quest.area, REG) if s.quest.id == quest_id)


async def finish_fish(user: User, n: int) -> None:
    await user.update_skill("fishing", lambda s: setattr(s.stats, "fish_caught", s.stats.fish_caught + n))


# ---- the data ------------------------------------------------------------------------------------------------------------------------
def test_every_area_has_a_story_and_three_side_quests():
    for area in REG.areas.areas:
        mine = [q for q in RULES.quests if q.area == area.id]
        assert any(q.chain == "story" for q in mine) and sum(q.chain == "side" for q in mine) == 3, area.id


def test_the_story_order_and_default_bits_cover_every_area():
    assert len(RULES.bits_per_minute) == len(RULES.rate) == len(REG.areas.areas)
    assert [q.area for q in RULES.quests] == sorted((q.area for q in RULES.quests), key=AREAS.index)


def test_every_quest_has_minutes_bits_and_a_reward_item_or_part():
    for q in RULES.quests:
        assert q.minutes > 0 and quests.reward_bits(q, REG) > 0, q.id
        assert q.reward.items or q.reward.named or q.reward.part, q.id


def test_quest_bits_are_minutes_times_the_area_minute_times_its_rate():
    for q in RULES.quests:
        index = REG.areas.area_index(q.area)
        expected = q.minutes * RULES.bits_per_minute[index] * RULES.rate[index]
        assert quests.reward_bits(q, REG) == round(expected), q.id


def test_the_quest_rate_never_rises_with_area():
    assert all(later <= earlier for earlier, later in zip(RULES.rate, RULES.rate[1:], strict=False))


def test_area_one_pays_inside_the_economy_guard_band():
    # the same 6k-25k bits an active minute that test_economy_guard.py holds a starter skill to
    assert 6_000 <= RULES.bits_per_minute[0] <= 25_000


def test_each_area_story_covers_half_of_the_next_ship_tier():
    # ship tier N is the one that sails you to area N, so area i's story (the one ending in "onward") is paid for by ship_tiers[i]
    for index, tier in enumerate(REG.areas.ship_tiers):
        story = [q for q in RULES.quests if q.area == AREAS[index] and q.chain == "story"]
        given: dict[str, int] = {}
        for q in story:
            for item_id, qty in q.reward.items.items():
                given[item_id] = given.get(item_id, 0) + qty
        for part, qty in tier.parts.items():
            assert given.get(part, 0) >= -(-qty // 2), (AREAS[index], part, qty, given.get(part, 0))


def test_a_bad_goal_fails_at_load(monkeypatch):
    from cococap.registry.models import QuestGoal

    bad = QuestGoal(kind="kills", enemy="no_such_enemy", target=1)
    quest = RULES.quests[0].model_copy(update={"goal": bad})
    reg = get_registry()
    broken = type(reg).__new__(type(reg))
    broken.__dict__.update(reg.__dict__)
    broken.quests = RULES.model_copy(update={"quests": [quest]})
    assert any("unknown enemy" in p for p in broken._validate_quests())


# ---- baselines, order, areas ---------------------------------------------------------------------------------------------------------
async def test_a_veteran_starts_a_counted_quest_at_zero(db):
    user = await User.get(1)
    await finish_fish(user, 500)  # (before the quest ever started: the 500 are not counted)
    s = await status_of(user, FIRST.id)
    assert (s.state, s.progress, s.target) == (quests.ACTIVE, 0, FIRST.goal.target)
    await finish_fish(user, FIRST.goal.target)
    assert (await status_of(user, FIRST.id)).state == quests.READY


async def test_an_absolute_goal_finishes_at_once(db):
    user = await User.get(1)
    level_quest = next(q for q in RULES.quests if q.goal.kind == "level" and q.area == AREAS[0])
    await user.add_xp(level_quest.goal.skill, User.level_to_xp(level_quest.goal.target) + 1)
    # (first the story quests before it have to be claimed, so check a side-free one: the level quest is a story step, so it is locked behind the first)
    assert (await status_of(user, level_quest.id)).state == quests.LOCKED
    await finish_fish(user, FIRST.goal.target)
    await quests.claim(user, FIRST.id, REG)
    assert (await status_of(user, level_quest.id)).state == quests.READY


async def test_story_quests_open_in_order_and_areas_need_reaching(db):
    user = await User.get(1)
    story = [q for q in RULES.quests if q.area == AREAS[0] and q.chain == "story"]
    states = [s.state for s in await quests.status(user, AREAS[0], REG) if s.quest.chain == "story"]
    assert states[0] == quests.ACTIVE and set(states[1:]) == {quests.LOCKED}
    later = next(q for q in RULES.quests if q.area == AREAS[2] and q.chain == "story")
    assert (await status_of(user, later.id)).state == quests.LOCKED
    await reach(user, AREAS[2])
    assert (await status_of(user, later.id)).state == quests.ACTIVE  # (an area's first story step opens on arrival, no earlier area needed)
    assert story  # (sanity)


async def test_side_quests_are_open_as_soon_as_the_area_is_reached(db):
    user = await User.get(1)
    side = next(q for q in RULES.quests if q.area == AREAS[0] and q.chain == "side")
    assert (await status_of(user, side.id)).state == quests.ACTIVE


# ---- claiming ----------------------------------------------------------------------------------------------------------------------
async def test_claim_pays_bits_once_and_refuses_a_second_time(db):
    user = await User.get(1)
    with pytest.raises(GameRuleError, match="not finished"):
        await quests.claim(user, FIRST.id, REG)
    await finish_fish(user, FIRST.goal.target)
    before = (await User.get(1)).purse
    done = await quests.claim(user, FIRST.id, REG)
    assert done.reward_bits == quests.reward_bits(FIRST, REG) > 0
    assert (await User.get(1)).purse == before + done.reward_bits
    with pytest.raises(GameRuleError, match="already"):
        await quests.claim(user, FIRST.id, REG)
    assert (await status_of(user, FIRST.id)).state == quests.CLAIMED


async def test_two_claims_at_once_pay_once(db):
    user = await User.get(1)
    await quests.refresh(user, REG)  # (the quest starts counting now, before the fish are caught)
    await finish_fish(user, FIRST.goal.target)
    before = (await User.get(1)).purse
    results = await asyncio.gather(quests.claim(user, FIRST.id, REG), quests.claim(user, FIRST.id, REG), return_exceptions=True)
    assert sum(isinstance(r, GameRuleError) for r in results) == 1
    assert (await User.get(1)).purse == before + quests.reward_bits(FIRST, REG)


async def test_a_claim_pays_its_items_and_a_part(db):
    user = await User.get(1)
    quest = next(q for q in RULES.quests if q.reward.part and q.reward.items and q.goal.kind == "ship_tier")
    await reach(user, quest.area, tier=quest.goal.target)
    # (the story steps before it do not matter here: claim is what is under test, so open it by claiming the chain before it)
    chain = [q for q in RULES.quests if q.area == quest.area and q.chain == "story"]
    for earlier in chain[: chain.index(quest)]:
        await community.update(f"quests:{user.id}", {"active": {}, "claimed": []}, lambda d, e=earlier: d["claimed"].append(e.id))
    parts_before = len([i for i in await user.instances() if i.template_id.startswith("part_")])
    done = await quests.claim(user, quest.id, REG, random.Random(0))
    assert done.part_line
    assert len([i for i in await user.instances() if i.template_id.startswith("part_")]) == parts_before + 1
    for item_id, qty in quest.reward.items.items():
        assert await user.item_quantity(item_id) == qty


async def test_ready_count_counts_finished_unclaimed_quests(db):
    user = await User.get(1)
    assert await quests.ready_count(user, REG) == 0  # (this also starts the first quest counting)
    await finish_fish(user, FIRST.goal.target)
    assert await quests.ready_count(user, REG) == 1
    await quests.claim(user, FIRST.id, REG)
    assert await quests.ready_count(user, REG) == 0


async def test_smithing_a_tool_counts_for_quests(db):
    from tests.test_smithing import give_part, smith_with

    user = await User.get(1)
    ids = {slot: (await give_part(user, slot, 1, [])).id for slot in ("base", "trim")}  # tools take 2 parts now
    await smith_with(user, ids)
    assert await user.get_stat("smithed_tools") == 1 and await user.get_stat("smithed_weapons") == 0


# ---- the Map's three tabs ----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("tab", ["map", "shops", "quests"])
async def test_every_map_tab_renders_valid_layout(db, tab):
    from tests.test_hub import hub

    nav, _ = await hub("map", tab=tab)
    assert nav.screen.tab == tab
    nav.to_components()
    assert nav.total_children_count <= 40 and nav.content_length() <= 4000


@pytest.mark.parametrize("area_id", AREAS)
async def test_the_quests_tab_fits_in_discord_for_every_area(db, area_id):
    from tests.test_hub import hub

    user = await User.get(1)
    await reach(user, area_id)
    nav, _ = await hub("map", tab="quests")
    nav.to_components()
    assert nav.total_children_count <= 40 and nav.content_length() <= 4000


async def test_the_quests_tab_claims_a_finished_quest_with_its_dialogue(db):
    from tests.test_hub import all_text, click, hub

    user = await User.get(1)
    await quests.refresh(user, REG)
    nav, inter = await hub("map", tab="quests")
    assert FIRST.title in all_text(nav)
    await click(nav, inter, "Talk")  # the intro
    for _ in FIRST.intro:
        assert nav.screen.id == "dialogue"
        await click(nav, inter, "Continue")
    assert nav.screen.id == "map" and nav.screen.tab == "quests"
    await finish_fish(user, FIRST.goal.target)
    nav, inter = await hub("map", tab="quests")
    before = (await User.get(1)).purse
    await click(nav, inter, "Claim")
    for _ in FIRST.outro:
        assert nav.screen.id == "dialogue"
        await click(nav, inter, "Continue")
    assert nav.screen.id == "map" and "done" in all_text(nav)
    assert (await User.get(1)).purse == before + quests.reward_bits(FIRST, REG)


async def test_the_map_tab_says_when_a_quest_is_ready_and_home_lights_the_map(db):
    from tests.test_hub import all_text, hub

    user = await User.get(1)
    await quests.refresh(user, REG)
    await finish_fish(user, FIRST.goal.target)
    nav, _ = await hub("map")
    assert "Quest ready" in all_text(nav)
    nav, _ = await hub("home")
    import discord

    sections = [c for c in nav.walk_children() if isinstance(c, discord.ui.Section) and "Map" in " ".join(getattr(t, "content", "") for t in c.children)]
    assert sections[0].accessory.style == discord.ButtonStyle.success


# ---- quest items, side-quest stories, tabs ----------------------------------------------------------------------------------------------
FINDS = [q for q in RULES.quests if q.find is not None]


def test_quest_items_are_unsellable_and_have_their_own_label():
    assert FINDS
    for q in FINDS:
        item = REG.item(q.find.item)
        assert item.is_quest and not item.sellable and not item.buyable and item.rarity_name == "Quest Item"
        assert q.goal.kind == "held" and q.goal.item == item.id and q.find.skill in REG.areas.areas[REG.areas.area_index(q.area)].skills


def test_side_quests_are_told_by_a_character_and_not_about_fighting():
    for q in RULES.quests:
        if q.chain == "side":
            assert q.speaker != "companion" and q.intro and q.outro, q.id
            assert q.goal.kind != "kills", q.id


def test_a_two_part_side_quest_waits_for_its_first_part():
    second = next(q for q in RULES.quests if q.after)
    assert RULES.quest(second.after).area == second.area


class _AlwaysLucky(random.Random):
    def random(self) -> float:  # every chance roll succeeds
        return 0.0


async def test_a_quest_item_turns_up_only_while_its_quest_is_open_and_is_handed_in(db):
    quest = next(q for q in FINDS if q.chain == "side")
    user = await User.get(1)
    lucky = _AlwaysLucky()
    await reach(user, quest.area)
    assert await quests.roll_finds(user, "combat", lucky, REG) == {}  # (not this skill)
    assert await quests.roll_finds(user, quest.find.skill, lucky, REG) == {}  # (not opened yet)
    await quests.refresh(user, REG)
    got = await quests.roll_finds(user, quest.find.skill, lucky, REG)
    assert got == {quest.find.item: 1}
    await user.add_item(quest.find.item)
    assert await quests.roll_finds(user, quest.find.skill, lucky, REG) == {}  # (held: never a second one)
    assert (await status_of(user, quest.id)).state == quests.READY
    await quests.claim(user, quest.id, REG)
    assert await user.item_quantity(quest.find.item) == 0  # (handed in and gone)
    assert await quests.roll_finds(user, quest.find.skill, lucky, REG) == {}  # (claimed: never again)


async def test_the_map_tabs_are_buttons_and_the_map_lists_places_by_name(db):
    from tests.test_hub import all_text, buttons, hub

    nav, _ = await hub("map")
    labels = [b.label for b in buttons(nav)]
    assert {"Map", "Shops", "Quests"} <= set(labels)
    first = REG.locations["fishing"][0]
    assert first.name in all_text(nav)
