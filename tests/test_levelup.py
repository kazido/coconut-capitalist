import pytest

from cococap.ui import levelup
from cococap.user import User


def test_message_names_the_skill_the_level_and_the_next_goal():
    xp = User.level_to_xp(12)
    text = levelup.message("mining", 11, 12, xp)
    assert "Mining" in text and "11 -> 12" in text and "to level 13" in text


def test_every_skill_with_an_icon_is_watched():
    assert set(levelup.SKILLS) == {"mining", "fishing", "foraging", "farming", "combat"}


@pytest.mark.levelups
async def test_a_click_that_levels_you_up_opens_the_level_up_screen_then_continue_shows_the_loot(db, monkeypatch):
    from cococap.services import foraging
    from tests.test_hub import all_text, chop, click, find_button, freeze_time, hub, with_axe

    freeze_time(monkeypatch)
    user = await with_axe()
    nav, inter = await hub("forage")

    def near_level_up(skill):
        skill.xp = User.level_to_xp(User.xp_to_level(skill.xp) + 1) - 1

    await user.update_skill("foraging", near_level_up)
    await click(nav, inter, "Chop a tree")
    nav.screen.tree = foraging.Tree(1, 1, 1)
    await chop(nav, inter)
    assert nav.screen.id == "levelup" and "level up!" in all_text(nav) and "bits" in all_text(nav)
    assert find_button(nav, "Share") is not None and inter.followup.send.await_count == 0  # its own screen, no popup
    await click(nav, inter, "Continue")
    assert nav.screen.id == "result"  # the loot of the click that levelled you up


@pytest.mark.levelups
async def test_jumping_several_levels_in_one_click_is_one_screen_old_to_new_and_pays_every_level_once(db):
    from cococap.services import levels

    user = await User.get(1)
    seen = await levelup.snapshot(user)
    start = user.purse
    await user.update_skill("mining", lambda s: setattr(s, "xp", User.level_to_xp(seen["mining"] + 5)))
    gained, pets_up, now = await levelup.rewards(user, seen)
    assert [r.skill for r in gained] == ["mining"] and not pets_up
    r = gained[0]
    assert r.old == seen["mining"] and r.new == now["mining"] > r.old + 1
    assert r.bits == sum(levels.level_bits(lv, 0) for lv in range(r.old + 1, r.new + 1))  # every level in the jump, in area 1
    await user.refresh()
    assert user.purse - start == r.bits
    before = user.purse
    again, _, _ = await levelup.rewards(user, seen)  # the same jump seen again (a double check) pays nothing more
    await user.refresh()
    assert again[0].bits == 0 and user.purse == before
    text = "\n".join(await levelup.reward_lines(user, r))
    assert f"{r.old} -> {r.new}" in text and "bits" in text


@pytest.mark.levelups
async def test_the_active_pet_levelling_up_rides_on_the_same_screen(db):
    from cococap.registry import get_registry
    from cococap.services import pets

    reg = get_registry()
    user = await User.get(1)

    def adopt(house):
        from cococap.models.pethouse import OwnedPet

        house.pets["drizzle"] = OwnedPet(stars=1, xp=0)
        house.active = "drizzle"

    await user.update_pethouse(adopt)
    seen = await levelup.snapshot(user)
    assert seen["pet:drizzle"] == 1
    await user.update_pethouse(lambda h: setattr(h.pets["drizzle"], "xp", pets.level_xp(3, reg.pets["drizzle"].rarity, reg)))
    _, pet_lines, _ = await levelup.rewards(user, seen)
    assert len(pet_lines) == 1 and "Drizzle" in pet_lines[0] and "1 -> 3" in pet_lines[0]


async def test_the_pets_xp_bonus_sits_next_to_the_xp_in_the_totals_line(db):
    from cococap.models.pethouse import OwnedPet
    from cococap.registry import get_registry
    from cococap.services import pets

    reg = get_registry()
    pet = next(p for p in reg.pets.values() if any(b.stat == "xp_all" for b in p.bonuses))
    user = await User.get(1)

    def adopt(house):
        house.pets[pet.id] = OwnedPet(stars=1, xp=pets.level_xp(reg.economy.pets.max_level, pet.rarity, reg))
        house.active = pet.id

    await user.update_pethouse(adopt)
    lines = await levelup.tag_pet_xp(user, "forage", ["✨ **+40** xp", "other"])
    assert pet.emoji in lines[0] and "(" in lines[0] and lines[1] == "other"
    assert await levelup.tag_pet_xp(user, "casino", ["✨ **+40** xp"]) == ["✨ **+40** xp"]
