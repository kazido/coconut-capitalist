"""The /play hub: every screen renders to a valid Components V2 layout, navigation never dead-ends,
and each screen's buttons call the right service and redraw."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from discord import ui

from cococap.errors import CustomError
from cococap.registry import get_registry
from cococap.registry.models import LOCATIONS_PER_AREA
from cococap.screens import SCREENS, open_screen
from cococap.services.economy import OnCooldown
from cococap.ui import Navigator, PromptModal
from cococap.user import User
from tests.conftest import set_columns
from tests.test_farm_fields import open_all_zones


def fake_interaction(user_id=1, name="tester"):
    inter = MagicMock()
    inter.user = SimpleNamespace(id=user_id, name=name, display_name=name, display_avatar=SimpleNamespace(url="http://x/a.png"))
    inter.extras = {}
    inter.data = {"options": []}
    inter.response = MagicMock(
        send_message=AsyncMock(), edit_message=AsyncMock(), send_modal=AsyncMock(),
        defer=AsyncMock(), is_done=MagicMock(return_value=False),
    )
    inter.original_response = AsyncMock(return_value=SimpleNamespace(edit=AsyncMock()))
    inter.edit_original_response = AsyncMock()
    inter.followup = MagicMock(send=AsyncMock())
    inter.client = SimpleNamespace(
        get_user=lambda uid: SimpleNamespace(display_name=f"user{uid}", id=uid, bot=False, mention=f"<@{uid}>"),
        fetch_user=AsyncMock(),
    )
    return inter


async def hub(screen="home", user_id=1, **state):
    inter = fake_interaction(user_id)
    nav = await open_screen(inter, screen, **state)
    inter.followup.send.reset_mock()  # forget the notice popup (tests/test_news.py) so popup counts start at 0
    return nav, inter


def buttons(nav):
    return [c for c in nav.walk_children() if isinstance(c, ui.Button)]


def check_in_open_button(nav):
    """The Open button of the Check-in section on Home."""
    sections = [c for c in nav.walk_children() if isinstance(c, ui.Section) and "Check-in" in " ".join(getattr(t, "content", "") for t in c.children)]
    return sections[0].accessory


def find_button(nav, label=None, emoji=None):
    for b in buttons(nav):
        if (label is None or b.label == label) and (emoji is None or (b.emoji and str(b.emoji) == emoji)):
            return b
    raise AssertionError(f"no button label={label!r} emoji={emoji!r}; have {[(b.label, str(b.emoji)) for b in buttons(nav)]}")


async def continue_through(nav, inter, label="Continue"):
    """Click Continue on the reward screen (the one and only page of an action) until the screen it came from is back."""
    while nav.screen.id == "result" and any(b.label == label for b in buttons(nav)):  # (a mine's last page ends with its own choices: Mine again, wyrmhole, ...)
        await click(nav, inter, label)


def selects(nav):
    return [c for c in nav.walk_children() if isinstance(c, ui.Select)]


def select_named(nav, placeholder):
    return next(s for s in selects(nav) if s.placeholder.startswith(placeholder))


def all_text(nav):
    return "\n".join(c.content for c in nav.walk_children() if isinstance(c, ui.TextDisplay))


async def click(nav, inter, label=None, emoji=None):
    button = find_button(nav, label, emoji)
    inter.response.edit_message.reset_mock()
    await button.callback(inter)


async def chop(nav, inter, zone=1):
    """Chop in the style the spot's grain likes (the player knows their grains)."""
    from cococap.services import foraging as forage

    letter = nav.screen.spot.stance(get_registry().foraging)
    await click(nav, inter, forage.STANCES[letter][0])


async def choose(nav, inter, select, value):
    select._values = [value]
    inter.response.edit_message.reset_mock()
    await select.callback(inter)


# ---- every screen is valid --------------------------------------------------------------------
@pytest.mark.parametrize("screen_id", list(SCREENS))
async def test_every_screen_renders_valid_layout_within_discord_limits(db, screen_id):
    nav, inter = await hub(screen_id)
    nav.to_components()  # raises if the structure is invalid
    assert nav.total_children_count <= 40, nav.total_children_count
    assert nav.content_length() <= 4000
    assert inter.response.send_message.await_args.kwargs["view"] is nav


@pytest.mark.parametrize("tab", list(SCREENS["fishlog"].panes))
async def test_every_fishlog_tab_renders_valid_layout(db, tab):
    nav, _ = await hub("fishlog", tab=tab)
    assert nav.screen.tab == tab
    nav.to_components()  # raises if the structure is invalid
    assert nav.total_children_count <= 40, nav.total_children_count
    assert nav.content_length() <= 4000


@pytest.mark.parametrize("tab", list(SCREENS["trees"].panes))
async def test_every_trees_tab_renders_valid_layout(db, tab):
    nav, _ = await hub("trees", tab=tab)
    assert nav.screen.tab == tab
    nav.to_components()  # raises if the structure is invalid
    assert nav.total_children_count <= 40, nav.total_children_count
    assert nav.content_length() <= 4000


@pytest.mark.parametrize("tab", list(SCREENS["pets"].panes))
async def test_every_pets_tab_renders_valid_layout(db, tab):
    nav, _ = await hub("pets", tab=tab)
    assert nav.screen.tab == tab
    nav.to_components()  # raises if the structure is invalid
    assert nav.total_children_count <= 40, nav.total_children_count
    assert nav.content_length() <= 4000


@pytest.mark.parametrize("tab", list(SCREENS["tools"].panes))
async def test_every_tools_tab_renders_valid_layout(db, tab):
    nav, _ = await hub("tools", tab=tab)
    assert nav.screen.tab == tab
    nav.to_components()  # raises if the structure is invalid
    assert nav.total_children_count <= 40, nav.total_children_count
    assert nav.content_length() <= 4000


@pytest.mark.parametrize("tab", list(SCREENS["player"].panes))
async def test_every_player_tab_renders_valid_layout(db, tab):
    nav, _ = await hub("player", tab=tab)
    assert nav.screen.tab == tab
    nav.to_components()  # raises if the structure is invalid
    assert nav.total_children_count <= 40, nav.total_children_count
    assert nav.content_length() <= 4000


@pytest.mark.parametrize("tab", list(SCREENS["shop"].panes))
async def test_every_shop_tab_renders_valid_layout(db, tab):
    nav, _ = await hub("shop", tab=tab)
    assert nav.screen.tab == tab
    nav.to_components()  # raises if the structure is invalid
    assert nav.total_children_count <= 40, nav.total_children_count
    assert nav.content_length() <= 4000


@pytest.mark.parametrize("tab", list(SCREENS["games"].panes))
async def test_every_games_tab_renders_valid_layout(db, tab):
    nav, _ = await hub("games", tab=tab)
    assert nav.screen.tab == tab
    nav.to_components()  # raises if the structure is invalid
    assert nav.total_children_count <= 40, nav.total_children_count
    assert nav.content_length() <= 4000


async def test_the_reactor_page_renders_valid_layout(db):
    nav, _ = await hub("reactor")
    nav.to_components()  # raises if the structure is invalid
    assert nav.total_children_count <= 40, nav.total_children_count
    assert nav.content_length() <= 4000



# ---- navigation -------------------------------------------------------------------------------
async def test_home_buttons_open_screens_and_back_returns(db):
    nav, inter = await hub("home")
    assert find_button(nav, "Home").disabled and find_button(nav, "Back").disabled
    sections = [c for c in nav.walk_children() if isinstance(c, ui.Section) and isinstance(c.accessory, ui.Button)]
    assert len(sections) == 6  # map, crafting, shipments, inventory, pets, check-in
    await sections[0].accessory.callback(inter)
    assert nav.screen.id != "home" and not find_button(nav, "Back").disabled
    await click(nav, inter, "Back")
    assert nav.screen.id == "home"





async def test_shortcut_commands_start_with_home_behind_them(db):
    nav, _ = await hub("shop")
    assert nav.stack == ["home", "shop"]
    assert not find_button(nav, "Back").disabled


async def test_strangers_cannot_use_someone_elses_hub(db):
    nav, _ = await hub("home", user_id=1)
    stranger = fake_interaction(2)
    assert await nav.interaction_check(stranger) is False
    assert "isn't your menu" in stranger.response.send_message.await_args.args[0]
    assert await nav.interaction_check(fake_interaction(1)) is True


async def test_timeout_deletes_the_message(db):
    nav, _ = await hub("home")
    nav.message = SimpleNamespace(edit=AsyncMock(), delete=AsyncMock())
    await nav.on_timeout()
    nav.message.delete.assert_awaited()
    nav.message.edit.assert_not_awaited()


async def test_timeout_disables_the_controls_when_delete_fails(db):
    nav, _ = await hub("home")
    nav.message = SimpleNamespace(edit=AsyncMock(), delete=AsyncMock(side_effect=discord.Forbidden(MagicMock(status=403), "no")))
    await nav.on_timeout()
    assert all(b.disabled for b in buttons(nav)) and all(s.disabled for s in selects(nav))
    nav.message.edit.assert_awaited()


async def test_rule_errors_are_shown_but_bugs_are_not_leaked(db):
    nav, _ = await hub("home")
    inter = fake_interaction()
    await nav.on_error(inter, OnCooldown(60), None)
    assert inter.response.send_message.await_args.args[0] == "That isn't ready yet."
    inter = fake_interaction()
    await nav.on_error(inter, RuntimeError("sqlite:///secret/path"), None)
    assert "secret" not in inter.response.send_message.await_args.args[0]
    followup = fake_interaction()
    followup.response.is_done.return_value = True
    await nav.on_error(followup, CustomError("nope"), None)
    followup.followup.send.assert_awaited_with("nope", ephemeral=True)


# ---- check-in -----------------------------------------------------------------------------------
async def test_checkin_claims_pay_once_and_buttons_lock(db):
    nav, inter = await hub("checkin")
    await click(nav, inter, "Claim")  # the first Claim button is Work
    user = await User.get(1)
    assert user.purse == 1000 + 2500
    assert "Work: +2,500" in all_text(nav)
    # work is now on cooldown: the remaining buttons are Daily / Weekly claims plus a disabled timer
    assert any(b.disabled and "h" in (b.label or "") for b in buttons(nav))
    assert len([b for b in buttons(nav) if b.label == "Claim"]) == 2


async def test_checkin_rejects_a_stale_double_claim(db):
    nav, inter = await hub("checkin")
    stale_claim = find_button(nav, "Claim")
    await stale_claim.callback(inter)
    with pytest.raises(OnCooldown):
        await stale_claim.callback(inter)  # a button from before the claim, clicked again
    assert (await User.get(1)).purse == 3500


# ---- rank / settings / profile / stats ---------------------------------------------------------
async def test_rank_up_button_needs_tokens_then_works(db):
    nav, inter = await hub("rank")
    assert not find_button(nav, "Rank up").disabled  # rank 1 costs 0 tokens
    await click(nav, inter, "Rank up")
    assert (await User.get(1)).rank == 1 and "Peasant" in all_text(nav)
    assert find_button(nav, "Rank up").disabled  # rank 2 costs 10 tokens
    await set_columns(await User.get(1), tokens=10)
    await nav.screen.refresh(inter)
    await click(nav, inter, "Rank up")
    assert (await User.get(1)).rank == 2


async def test_rank_screen_at_max_rank(db):
    await set_columns(await User.get(1), rank=max(get_registry().ranks))
    nav, _ = await hub("rank")
    assert "max rank" in all_text(nav) and not any(b.label == "Rank up" for b in buttons(nav))


async def test_settings_page_lists_each_setting_with_a_toggle_that_saves(db):
    nav, inter = await hub("settings")
    assert "Confirm tool upgrades" in all_text(nav)
    off = next(b for b in buttons(nav) if b.label == "OFF")
    await off.callback(inter)
    assert (await User.get(1)).settings.confirm_upgrades is True and next(b for b in buttons(nav) if b.label == "ON")


async def test_profile_and_home_show_balances_and_levels(db):
    nav, _ = await hub("player", tab="profile")
    text = all_text(nav)
    assert "1,000" in text and "Mining" in text and "Lv 1" in text
    home, _ = await hub("home")
    assert "Unranked" in all_text(home) and "✅ Check-in ready" in all_text(home)


async def test_stats_pages_switch_with_the_select(db):
    user = await User.get(1)
    await user.inc_stat("hl_wins", 3)
    nav, inter = await hub("player", tab="stats")
    await choose(nav, inter, select_named(nav, "Pick a page"), "minigames")
    assert "Wins: `3`" in all_text(nav)


async def test_top_select_changes_category_and_shortcut_preselects_it(db):
    from cococap.exts.economy.top import TopCategories

    await set_columns(await User.get(1), luckbucks=77)
    nav, inter = await hub("player", tab="top")
    assert "tester" in all_text(nav)
    await choose(nav, inter, select_named(nav, "Pick a leaderboard"), "luckbucks")
    assert "77" in all_text(nav) and "Luckbucks" in all_text(nav)
    nav2, _ = await hub("player", tab="top", category=TopCategories.LUCKBUCKS)
    assert nav2.screen.category is TopCategories.LUCKBUCKS


# ---- shop / inventory ---------------------------------------------------------------------------
async def submit(inter, text):
    """Pretend the player typed `text` into the modal the last click opened."""
    modal = inter.response.send_modal.await_args.args[0]
    assert isinstance(modal, PromptModal)
    modal.field._value = text
    return modal


async def test_shop_buy_opens_a_modal_and_buying_works(db):
    await set_columns(await User.get(1), purse=10_000_000)
    nav, inter = await hub("shop")
    await click(nav, inter, emoji="🌽")  # seeds stack, so they ask how many (tools do not: see the next test)
    await choose(nav, inter, select_named(nav, "Pick an item"), "seed_apple")  # (Farming now lists a basic accessory first)
    await click(nav, inter, "Buy custom")
    modal = await submit(inter, "2")
    await modal.on_submit(inter)
    user = await User.get(1)
    items, instances = await user.items(), await user.instances()
    assert len(instances) + sum(items.values()) == 2 and user.purse < 10_000_000
    assert "Bought 2" in all_text(nav)


async def test_the_shop_lists_no_tools_and_the_tools_page_claims_the_free_starters(db):
    from cococap.constants import STARTER_TOOLS

    reg = get_registry()
    await set_columns(await User.get(1), purse=10_000_000)
    nav, inter = await hub("shop")
    assert not any(reg.item(t).name in all_text(nav) for t in STARTER_TOOLS)
    nav, inter = await hub("tools")
    await click(nav, inter, "Claim free starter tools")
    user = await User.get(1)
    assert sorted(i.template_id for i in await user.instances()) == sorted(STARTER_TOOLS) and "You got" in all_text(nav)
    assert "Claim free starter tools" not in {b.label for b in buttons(nav)}  # nothing left to claim


async def test_shop_modal_rejects_nonsense_and_cant_overspend(db):
    def item_buy_buttons(nav):  # the per-item buttons (green: Buy 1x, Buy 10x), not the Buy/Sell mode toggle or Buy custom
        return [b for b in buttons(nav) if b.label in ("Buy 1x", "Buy 10x")]

    await set_columns(await User.get(1), purse=500)  # enough for the cheapest item (an apple seed), not the priciest
    nav, inter = await hub("shop")
    # the page is a list + one dropdown + the picked item's Buy 1x / Buy 10x / Buy custom, however many items it lists
    assert len(item_buy_buttons(nav)) == 2 and select_named(nav, "Pick an item").options
    # a brand-new player can afford the cheapest item but not the priciest: picking it disables Buy
    opts = select_named(nav, "Pick an item").options
    priciest = max((o.value for o in opts), key=lambda v: get_registry().item(v).price)
    await choose(nav, inter, select_named(nav, "Pick an item"), priciest)
    assert item_buy_buttons(nav)[0].disabled
    await set_columns(await User.get(1), purse=200_000)
    nav, inter = await hub("shop")
    await click(nav, inter, emoji="🌽")
    menu = select_named(nav, "Pick an item")
    await choose(nav, inter, menu, next(o.value for o in menu.options if o.value.startswith("seed_")))
    await click(nav, inter, "Buy custom")
    modal = await submit(inter, "lots")
    with pytest.raises(CustomError, match="whole number"):
        await modal.on_submit(inter)
    modal.field._value = "0"
    with pytest.raises(CustomError, match="whole number"):
        await modal.on_submit(inter)
    assert (await User.get(1)).purse == 200_000


async def test_shop_sell_mode_sells_the_full_stack_by_default(db):
    user = await User.get(1)
    await user.add_item("material_gold_ore", 4)
    nav, inter = await hub("shop")
    await click(nav, inter, "Sell")
    await click(nav, inter, "Sell custom")
    modal = inter.response.send_modal.await_args.args[0]
    assert modal.field.default == "4"
    modal.field._value = "4"
    await modal.on_submit(inter)
    assert (await User.get(1)).purse == 1000 + 4 * get_registry().item("material_gold_ore").sell_price and await user.items() == {}


async def test_inventory_lists_items_only_and_has_inspect_and_tools_buttons(db):
    from cococap.services.equipment import equip

    user = await User.get(1)
    await user.add_item("material_copper_ore", 7)
    for template, skill in (("tool_axe_starter", "foraging"), ("tool_can_tin", "farming")):
        await equip(user, skill, (await user.give_instance(template)).id)
    nav, inter = await hub("inventory")
    text = all_text(nav)
    assert "7 Copper Ore" in text and "Starter Axe" in text and "Watering Can" in text  # owned tools are listed too
    labels = {b.label for b in buttons(nav)}
    assert {"Inspect", "Tools"} <= labels and "Sell" not in labels and "Enchant" not in labels and "Upgrade tools" not in labels
    await click(nav, inter, "Tools")
    assert nav.screen.id == "tools"


async def test_inventory_marks_an_equipped_tool_with_a_check(db):
    from cococap.services.equipment import equip

    user = await User.get(1)
    pick = await user.give_instance("tool_pickaxe_rookie")
    await equip(user, "mining", pick.id)
    nav, _ = await hub("inventory")
    assert any("Rookie Pickaxe" in line and "✅" in line for line in all_text(nav).split("\n"))


async def test_inventory_marks_an_equipped_tool_with_a_check(db):
    from cococap.services.equipment import equip

    user = await User.get(1)
    pick = await user.give_instance("tool_pickaxe_rookie")
    await equip(user, "mining", pick.id)
    nav, _ = await hub("inventory")
    assert any("Rookie Pickaxe" in line and "✅" in line for line in all_text(nav).split("\n"))


async def test_inventory_marks_an_equipped_tool_with_a_check(db):
    from cococap.services.equipment import equip

    user = await User.get(1)
    pick = await user.give_instance("tool_pickaxe_rookie")
    await equip(user, "mining", pick.id)
    nav, _ = await hub("inventory")
    assert any("Rookie Pickaxe" in line and "✅" in line for line in all_text(nav).split("\n"))


async def test_inventory_marks_an_equipped_tool_with_a_check(db):
    from cococap.services.equipment import equip

    user = await User.get(1)
    pick = await user.give_instance("tool_pickaxe_rookie")
    await equip(user, "mining", pick.id)
    nav, _ = await hub("inventory")
    assert any("Rookie Pickaxe" in line and "✅" in line for line in all_text(nav).split("\n"))


async def test_inspect_shows_an_item_page_and_back_returns(db):
    user = await User.get(1)
    await user.add_item("material_copper_ore", 7)
    nav, inter = await hub("inventory")
    await click(nav, inter, "Inspect")
    await choose(nav, inter, select_named(nav, "Pick an item to inspect..."), "item:material_copper_ore")
    text = all_text(nav)
    assert "Copper Ore" in text and "7" in text and not any(b.label == "Inspect" for b in buttons(nav))
    await click(nav, inter, "Back")
    assert find_button(nav, "Inspect")


async def test_inspect_a_tool_part_shows_its_tier_and_traits(db):
    from cococap.registry import get_registry

    rules = get_registry().smithing
    trait = rules.trait_pool[0]
    user = await User.get(1)
    part = await user.give_instance("part_base", rolled={"tier": 3}, traits=[trait.id])
    nav, inter = await hub("inventory")
    await click(nav, inter, "Inspect")
    await choose(nav, inter, select_named(nav, "Pick an item to inspect..."), f"part:{part.id}")
    text = all_text(nav)
    assert "Base Part (T3)" in text and trait.name in text


async def test_inspect_is_off_when_you_have_nothing(db):
    nav, _ = await hub("inventory")
    assert "don't have any items" in all_text(nav) and find_button(nav, "Inspect").disabled


async def test_the_tools_page_lists_one_tool_per_skill_including_the_can(db):
    user = await User.get(1)
    for template in ("tool_axe_starter", "tool_can_tin", "tool_pickaxe_rookie", "tool_rod_starter"):
        await user.give_instance(template)
    nav, inter = await hub("tools")
    for name, skill in (("Starter Axe", "Foraging"), ("Tin Watering Can", "Farming"), ("Rookie Pickaxe", "Mining"), ("Starter Rod", "Fishing")):
        await choose(nav, inter, select_named(nav, "Switch skill"), skill.lower())  # one tool on screen at a time
        text = all_text(nav)
        assert name in text and skill in text and "power" in text
    assert "✅" not in all_text(nav)


async def test_the_tools_page_is_a_compact_list_without_equip_buttons_and_leads_to_upgrades(db):
    from cococap.services.equipment import equip

    user = await User.get(1)
    axe = await user.give_instance("tool_axe_starter")
    await user.give_instance("tool_can_tin")
    await equip(user, "foraging", axe.id)
    nav, inter = await hub("tools", skill="foraging")
    assert "Starter Axe" in all_text(nav) and "✅" in all_text(nav) and find_button(nav, "Equipped").disabled
    await choose(nav, inter, select_named(nav, "Switch skill"), "farming")
    assert "Tin Watering Can" in all_text(nav) and not find_button(nav, "Equip").disabled
    await click(nav, inter, "Enchant")
    assert nav.screen.tab == "enchant" and nav.screen.id == "tools"
    await click(nav, inter, "Back to the tool")
    assert nav.screen.tab == "tools"


async def test_the_tools_page_flips_to_a_spare_pickaxe_and_equips_it(db):
    user = await User.get(1)
    first = await user.give_instance("tool_pickaxe_rookie")
    second = await user.give_instance("tool_pickaxe_rookie")
    nav, inter = await hub("tools", skill="mining")
    other = second.id if nav.screen.viewing == first.id else first.id
    await [b for b in buttons(nav) if b.label is None][-1].callback(inter)  # the emoji-only ▶ arrow
    assert nav.screen.viewing == other
    await click(nav, inter, "Equip")
    assert (await user.skill("mining")).equipped_instance_id == other


async def test_the_tools_page_flips_to_a_spare_pickaxe_and_equips_it(db):
    user = await User.get(1)
    first = await user.give_instance("tool_pickaxe_rookie")
    second = await user.give_instance("tool_pickaxe_rookie")
    nav, inter = await hub("tools", skill="mining")
    other = second.id if nav.screen.viewing == first.id else first.id
    await [b for b in buttons(nav) if b.label is None][-1].callback(inter)  # the emoji-only ▶ arrow
    assert nav.screen.viewing == other
    await click(nav, inter, "Equip")
    assert (await user.skill("mining")).equipped_instance_id == other


async def test_the_tools_page_flips_to_a_spare_pickaxe_and_equips_it(db):
    user = await User.get(1)
    first = await user.give_instance("tool_pickaxe_rookie")
    second = await user.give_instance("tool_pickaxe_rookie")
    nav, inter = await hub("tools", skill="mining")
    other = second.id if nav.screen.viewing == first.id else first.id
    await [b for b in buttons(nav) if b.label is None][-1].callback(inter)  # the emoji-only ▶ arrow
    assert nav.screen.viewing == other
    await click(nav, inter, "Equip")
    assert (await user.skill("mining")).equipped_instance_id == other


async def test_the_tools_page_flips_to_a_spare_pickaxe_and_equips_it(db):
    user = await User.get(1)
    first = await user.give_instance("tool_pickaxe_rookie")
    second = await user.give_instance("tool_pickaxe_rookie")
    nav, inter = await hub("tools", skill="mining")
    other = second.id if nav.screen.viewing == first.id else first.id
    await [b for b in buttons(nav) if b.label is None][-1].callback(inter)  # the emoji-only ▶ arrow
    assert nav.screen.viewing == other
    await click(nav, inter, "Equip")
    assert (await user.skill("mining")).equipped_instance_id == other


async def test_the_tools_page_shows_one_line_per_skill_and_the_empty_case(db):
    nav, _ = await hub("tools")
    assert "no tools yet" in all_text(nav)
    user = await User.get(1)
    for _ in range(30):
        await user.give_instance("tool_rod_starter")
    nav, _ = await hub("tools")
    assert all_text(nav).count("Starter Rod") == 1  # (a spare is not listed again)


async def test_inventory_paging(db):
    user = await User.get(1)
    stackables = [i for i in get_registry().items if not get_registry().item(i).is_instance]
    for item in stackables:
        await user.add_item(item, 1)
    pages = -(-len(stackables) // 12)
    assert pages >= 2
    nav, inter = await hub("inventory")
    assert find_button(nav, f"1/{pages}").disabled
    await click(nav, inter, emoji="▶️")
    assert find_button(nav, f"2/{pages}")
    await click(nav, inter, emoji="◀️")
    assert find_button(nav, f"1/{pages}")


async def test_empty_inventory_message(db):
    nav, _ = await hub("inventory")
    assert "don't have any items" in all_text(nav)


# ---- casino / mining ------------------------------------------------------------------------------






async def test_mining_screen_reactor_buttons(db):
    user = await User.get(1)
    await user.add_xp("mining", User.level_to_xp(10) + 1)
    await user.add_item("key_gemstone_sanity", 1)
    nav, inter = await hub("reactor")
    await click(nav, inter, "Insert gems")
    assert (await user.skill("mining")).reactor.core_1.gem_id == "key_gemstone_sanity"
    assert "Inserted: Sanity" in all_text(nav)
    assert "no mining materials to feed" in all_text(nav)  # nothing owned: no dropdown to pick from
    await user.add_item("material_copper_ore", 30)
    nav, inter = await hub("reactor")
    await choose(nav, inter, select_named(nav, "Feed the magnet"), "material_copper_ore")  # picking an ore says exactly what feeding it does
    assert "full needs" in all_text(nav)
    await choose(nav, inter, select_named(nav, "Feed the magnet"), "material_copper_ore")
    await click(nav, inter, "Feed 10")
    from cococap.services.mining import magnet_value

    cu = magnet_value("material_copper_ore", get_registry())
    assert "Fed the magnet **10 Copper Ore**" in all_text(nav) and (await user.skill("mining")).magnet_meter == 10 * cu and await user.item_quantity("material_copper_ore") == 20
    await click(nav, inter, "Magnet on")
    assert (await user.skill("mining")).magnet_on is False and find_button(nav, "Magnet off")
    assert find_button(nav, "Claim lodes").disabled





# ---- navigation without a menu; skills / games; shop sections --------------------------------
async def test_no_go_anywhere_menu_remains(db):
    nav, _ = await hub("home")
    assert selects(nav) == []


def reachable_from_home():
    seen, todo = {"home"}, ["home"]
    while todo:
        for target in SCREENS[todo.pop()].links:
            if target not in seen:
                seen.add(target)
                todo.append(target)
    return seen


def test_every_screen_is_reachable_by_following_links_from_home():
    assert reachable_from_home() == set(SCREENS)


async def test_home_links_really_open_the_declared_screens(db):
    for parent in ("home", "more", "map"):
        nav, inter = await hub(parent)
        openers = [c.accessory for c in nav.walk_children() if isinstance(c, ui.Section) and isinstance(c.accessory, ui.Button)
                   and not c.accessory.disabled and c.accessory.label == "Open"]
        quick = [b for b in buttons(nav) if b.emoji and b.label in ("Check-in", "Inventory", "Shop", "Trade", "Party", "Pets", "More", "Player", "Ranks")]
        opened = set()
        for opener in openers + quick:
            nav.stack, nav.screen = ["home"], None
            nav2, inter2 = await hub(parent)
            target = next(c for c in nav2.walk_children() if getattr(c, "label", None) == opener.label and getattr(c, "style", None) == opener.style)
            await target.callback(inter2)
            opened.add(nav2.screen.id)
        assert opened <= set(SCREENS[parent].links) and opened, (parent, opened)


async def go_to_area(user, index):
    from cococap.services import areas, community

    await community.update(areas._key(user.id), areas._DEFAULT, lambda d: d.update(tier=index, current=index, highest=index))


@pytest.mark.world
async def test_a_new_players_map_shows_only_fishing_and_combat_appears_at_its_level(db):
    nav, _ = await hub("map")
    text = all_text(nav)
    assert "Slime Hill" in text and "Fishing" in text
    assert "Combat" not in text and "Mining" not in text and "Smithing" not in text  # shut things are hidden, not greyed out
    gate = get_registry().areas.gate("combat")
    user = await User.get(1)
    await user.update_skill(gate.skill, lambda s: setattr(s, "xp", User.level_to_xp(gate.level + 1)))
    nav, _ = await hub("map")
    assert "Combat" in all_text(nav)


async def test_shop_has_a_section_per_skill_and_filters(db):
    reg = get_registry()
    await set_columns(await User.get(1), purse=50_000_000)
    nav, inter = await hub("shop")
    assert not any(b.label == "All" for b in buttons(nav))  # (no All filter: the first skill tab is the default)
    for emoji, skill in (("🌽", "farming"), ("🌳", "foraging"), ("⛏️", "mining")):
        if not any(i.skill == skill for i in reg.shop_items()):
            continue  # (a skill with nothing in the shop gets no section: mining's Scarab Bomb is crafted now)
        await click(nav, inter, emoji=emoji)
        shown = all_text(nav)
        locked = await farming.locked_seeds(await User.get(1))  # seeds of fields not reached yet are not on sale
        expected = sorted((i for i in reg.shop_items() if i.skill == skill and i.id not in locked), key=lambda i: (i.price, i.name))
        assert expected and all(i.name in shown for i in expected[:4]), skill
        others = [i for i in reg.shop_items() if i.skill != skill]
        assert not any(f"### {i.name}" in shown for i in others), skill
    assert "Tin Watering Can" not in all_text(nav)


# ---- the in-window casino (on the Games page) ---------------------------------------------------------
async def start_from_casino(game, bet="100", user_id=1):
    nav, inter = await hub("games", tab=game, user_id=user_id)
    await find_button(nav, "Play").callback(inter)
    modal = await submit(inter, bet)
    modal_inter = fake_interaction(user_id)
    await modal.on_submit(modal_inter)
    return nav, modal_inter


async def test_highlow_plays_inside_the_hub_window(db):
    nav, inter = await start_from_casino("highlow")
    assert nav.screen.id == "games" and nav.screen.tab == "highlow" and nav.screen.locked
    assert (await User.get(1)).luckbucks == 0
    assert find_button(nav, "Home").disabled and find_button(nav, "Back").disabled  # can't walk out mid-game
    nav.screen.game.roll = 9
    await find_button(nav, "High").callback(inter)
    assert "Correct" in all_text(nav) and "2×" in all_text(nav)
    await click(nav, inter, "Cash out 200")
    assert (await User.get(1)).luckbucks == 0 + 200
    assert not nav.screen.locked and not find_button(nav, "Home").disabled
    assert "Cashed out" in all_text(nav)
    await click(nav, inter, "Play again")
    assert nav.screen.game.bet == 100 and (await User.get(1)).luckbucks == 200 - 100


async def test_highlow_loss_screen_leaves_the_hub_free(db):
    nav, inter = await start_from_casino("highlow")
    nav.screen.game.roll = 2
    await find_button(nav, "High").callback(inter)
    assert "You lost" in all_text(nav)
    assert not nav.screen.locked and not find_button(nav, "Home").disabled


async def test_blackjack_plays_inside_the_hub_window(db):
    for seed_user in range(20, 60):
        nav, inter = await start_from_casino("blackjack", user_id=seed_user)
        if not nav.screen.game.finished:
            break
    else:
        pytest.skip("always dealt a natural")
    game = nav.screen.game
    assert nav.screen.locked and "Dealer" in all_text(nav) and any(b.label == "Fold" for b in buttons(nav))
    await find_button(nav, "Stand").callback(inter)
    assert game.finished and not nav.screen.locked and game.outcome in ("win", "lose", "push")
    assert any(w in all_text(nav) for w in ("win", "house wins", "Push"))


async def test_leaving_by_timeout_mid_game_settles_the_bet(db):
    nav, inter = await start_from_casino("highlow")
    assert (await User.get(1)).luckbucks == 0  # the whole 100-luckbuck stake is on the table
    nav.message = SimpleNamespace(edit=AsyncMock())
    await nav.on_timeout()
    assert (await User.get(1)).luckbucks == 100  # high-low abandon returns the pot


async def test_casino_rejects_a_bad_bet_without_opening_a_game(db):
    nav, inter = await hub("games", tab="highlow")
    await find_button(nav, "Play").callback(inter)
    modal = await submit(inter, "999999")
    with pytest.raises(Exception, match="Not enough"):
        await modal.on_submit(fake_interaction())
    assert nav.screen.id == "games" and nav.screen.tab == "highlow" and (await User.get(1)).luckbucks == 100


# ---- the mines (in-window) ----------------------------------------------------------------------------
from collections import Counter  # noqa: E402
from random import Random  # noqa: E402

from cococap.services import farming  # noqa: E402
from cococap.services import mining as mine_service  # noqa: E402


class Rig(Random):
    def __init__(self, value):
        super().__init__(1)
        self.value = value

    def random(self):
        return self.value


async def enter_mines(user_id=1):
    nav, inter = await hub("mining", user_id=user_id)
    await find_button(nav, "Enter the mines").callback(inter)
    assert nav.screen.id == "mine"
    return nav, inter


async def test_entering_the_mines_shows_the_meter_and_locks_navigation(db):
    nav, inter = await enter_mines()
    text = all_text(nav)
    assert "Row 1 of 30" in text and "**0%** collapse risk" in text
    assert find_button(nav, "Brace (1)") and find_button(nav, "Leave & bank")
    assert nav.screen.locked
    assert not {"Home", "Back"} & {b.label for b in buttons(nav)}  # a live run hides Home/Back: Leave & bank is the way out


async def test_digging_advances_depth_and_raises_danger(db):
    nav, inter = await enter_mines()
    run = nav.screen.run
    run.rng = Rig(0.99)
    await find_button(nav, "Dig").callback(inter)
    assert run.depth == 1 and run.danger > 0 and "Row 2 of 30" in all_text(nav)
    await find_button(nav, emoji="➡️").callback(inter)
    assert run.cursors == [3]


async def test_brace_button_lowers_danger_and_then_disables(db):
    nav, inter = await enter_mines()
    run = nav.screen.run
    run.danger = 40
    await click(nav, inter, "Brace (1)")
    assert run.danger == 40 - run.rules.descent.brace_amount and run.braces == 0
    assert find_button(nav, "Brace (0)").disabled


async def test_leave_banks_the_haul_and_unlocks_navigation(db):
    user = await User.get(1)
    nav, inter = await enter_mines()
    run = nav.screen.run
    run.rng = Rig(0.99)
    for _ in range(3):
        await find_button(nav, "Dig").callback(inter)
    carried = dict(run.haul)
    # the mine type is rolled on entry and some types scale xp, so expect the plain 30 times this run's multiplier
    expected_xp = round(30 * run.mine_type.xp_mult)
    await click(nav, inter, "Leave & bank")
    assert nav.screen.id == "result" and "climbed out safely" in all_text(nav) and nav.screen.locked  # the haul is shown first, then you carry on
    await continue_through(nav, inter)
    # banking may star some ore (run.haul is rewritten with the starred ids), but never adds or loses any
    items = await user.items()
    assert items == dict(run.haul) and sum(items.values()) == sum(carried.values())
    assert (await user.skill("mining")).xp == expected_xp
    await click(nav, inter, "Mine again")  # the reward screen is the last page of the mine: the next run starts from it
    assert nav.screen.run.depth == 0 and not nav.screen.run.finished
    nav2, inter2 = await enter_mines()  # ...or leave it for the Mining page
    nav2.screen.run.leave()
    await nav2.screen._end(None)
    await nav2.screen.refresh(inter2)
    await click(nav2, inter2, "Mining page")
    assert nav2.screen.id == "mining" and not nav2.screen.locked and not find_button(nav2, "Home").disabled


async def test_a_collapse_halves_the_haul_and_still_gives_xp(db):
    user = await User.get(1)
    nav, inter = await enter_mines()
    run = nav.screen.run
    run.rng = Rig(0.99)
    await find_button(nav, "Dig").callback(inter)
    run.haul = Counter(material_copper_ore=10)
    run.danger = 90
    run.rng = Rig(0.0)
    await find_button(nav, "Dig").callback(inter)
    assert "collapsed" in all_text(nav) and await user.item_quantity("material_copper_ore") == 5
    await continue_through(nav, inter)
    await click(nav, inter, "Mining page")
    assert (await user.skill("mining")).xp == 10 and not nav.screen.locked


async def test_a_wyrmhole_leads_to_a_one_pick_screen_and_banks_it(db):
    user = await User.get(1)
    nav, inter = await enter_mines()
    run = nav.screen.run
    run.wyrmholes_ahead()
    run._holes[0] = {2}
    await find_button(nav, "Dig").callback(inter)
    assert run.outcome == "wyrmhole" and "wyrmhole" in all_text(nav)
    await continue_through(nav, inter)
    await find_button(nav, "Enter the wyrmhole").callback(inter)
    assert nav.screen.id == "mine" and nav.screen.hole is not None and nav.screen.locked  # a small mine on the mine screen, not a Reactor tab
    rows = len(nav.screen.hole.rows)
    for _ in range(rows):
        await find_button(nav, "Dig").callback(inter)
    assert nav.screen.id == "result" and sum((await user.items()).values()) > 0  # the picks are a reward screen like any other
    assert (await user.skill("mining")).xp > 10  # (the wyrmhole pays xp per row)
    await continue_through(nav, inter, "Back to the mines")
    assert nav.screen.id == "mining"


async def _dig_into_a_wyrmhole(monkeypatch, carry=None):
    """A mine whose first lode is a wyrmhole, dug into; the hole is forced to be a small one."""
    real = mine_service.enter_wyrmhole

    async def small(user, rng, registry=None, *, small=None):
        return await real(user, rng, registry, small=True)

    monkeypatch.setattr(mine_service, "enter_wyrmhole", small)
    nav, inter = await enter_mines()
    run = nav.screen.run
    run.wyrmholes_ahead()
    run._holes[0] = {2}
    if carry:
        run.haul = Counter(carry)
    await find_button(nav, "Dig").callback(inter)
    return nav, inter, run


async def test_a_mine_page_has_no_button_to_a_wyrmhole_only_the_lode_leads_there(db):
    nav, inter = await enter_mines()
    assert not any("wyrmhole" in (b.label or "").lower() for b in buttons(nav))


async def test_digging_a_wyrmhole_banks_the_pack_then_the_small_hole_is_one_pick_per_row(db, monkeypatch):
    user = await User.get(1)
    nav, inter, run = await _dig_into_a_wyrmhole(monkeypatch, carry={"material_copper_ore": 7})
    assert run.outcome == "wyrmhole" and await user.item_quantity("material_copper_ore") == 7  # banked first
    await continue_through(nav, inter)
    await find_button(nav, "Enter the wyrmhole").callback(inter)
    assert nav.screen.id == "mine" and nav.screen.locked
    hole = nav.screen.hole
    rows = len(hole.rows)
    assert hole.small and f"Row **1** of {rows}" in all_text(nav)
    for r in range(rows):
        assert nav.screen.id == "mine" and hole.row == r and nav.screen.locked
        await find_button(nav, "Dig").callback(inter)
    assert nav.screen.id == "result" and hole.finished and hole.banked
    for item_id, qty in hole.loot().items():
        assert await user.item_quantity(item_id) >= qty
    await continue_through(nav, inter, "Back to the mines")
    assert nav.screen.id == "mining"


async def test_walking_away_mid_small_wyrmhole_banks_the_rest(db, monkeypatch):
    user = await User.get(1)
    nav, inter, run = await _dig_into_a_wyrmhole(monkeypatch)
    await continue_through(nav, inter)
    await find_button(nav, "Enter the wyrmhole").callback(inter)
    await find_button(nav, "Dig").callback(inter)
    hole = nav.screen.hole
    assert not hole.finished
    await nav.screen.on_abandon()
    assert hole.banked and len(hole.picks) == len(hole.rows)
    for item_id, qty in hole.loot().items():
        assert await user.item_quantity(item_id) >= qty


async def test_scarab_answered_in_time_pays_out_and_late_or_wrong_does_not(db):
    import time

    from cococap.services.mining import ScarabChallenge

    for answer, delay, rewarded in (("lantern", 0, True), ("lantern", 999, False), ("nope", 0, False)):
        user = await User.get(1)
        before = (sum((await user.items()).values()), (await user.skill("mining")).xp)
        nav, inter = await enter_mines()
        nav.screen.run.leave()
        await nav.screen._end(None)
        nav.screen.challenge = ScarabChallenge("lantern", "ternlan", 30)
        nav.screen.challenge_deadline = time.time() + 30 - delay
        nav.screen._show_loot()  # (the reward screen carries the scarab's buttons)
        await nav.screen.refresh(inter)
        await continue_through(nav, inter)
        await find_button(nav, "Answer").callback(inter)
        modal = await submit(inter, answer)
        await modal.on_submit(fake_interaction())
        after = (sum((await user.items()).values()), (await user.skill("mining")).xp)
        assert (after != before) is rewarded, (answer, delay)  # (a prize is items, xp, or both)


async def test_the_scarab_greys_out_mine_again_until_answered_or_ignored_and_there_is_no_second_page(db):
    import time

    from cococap.services.mining import ScarabChallenge

    nav, inter = await enter_mines()
    nav.screen.run.leave()
    await nav.screen._end(None)
    nav.screen.challenge = ScarabChallenge("lantern", "ternlan", 30)
    nav.screen.challenge_deadline = time.time() + 30
    nav.screen._show_loot()
    await nav.screen.refresh(inter)
    assert find_button(nav, "Mine again").disabled
    await find_button(nav, "Ignore").callback(inter)
    assert nav.screen.id == "result" and not find_button(nav, "Mine again").disabled  # the loot screen again, now free to go on


async def test_when_the_scarab_timer_runs_out_the_page_reveals_the_word_by_itself(db):
    import time

    from cococap.services.mining import ScarabChallenge

    nav, inter = await enter_mines()
    mine = nav.screen
    mine.run.leave()
    await mine._end(None)
    scroll = mine.challenge = ScarabChallenge("lantern", "ternlan", 30)
    mine.challenge_deadline = time.time() - 1  # already out of time
    mine._show_loot()
    await mine.refresh(inter)
    nav.message = SimpleNamespace(edit=AsyncMock())
    await nav.redraw_by_itself(lambda: mine._expire_scarab(scroll))
    assert nav.screen.id == "result" and "lantern" in all_text(nav)
    assert not find_button(nav, "Mine again").disabled and nav.message.edit.await_count == 1
    await nav.redraw_by_itself(lambda: mine._expire_scarab(scroll))
    assert nav.message.edit.await_count == 1  # it leaves only once


async def test_leaving_the_hub_idle_mid_run_banks_the_haul(db):
    user = await User.get(1)
    nav, inter = await enter_mines()
    nav.screen.run.rng = Rig(0.99)
    await find_button(nav, "Dig").callback(inter)
    carried = dict(nav.screen.run.haul)
    nav.message = SimpleNamespace(edit=AsyncMock())
    await nav.on_timeout()
    # banking may star some ore (the run's haul is rewritten with the starred ids) but never adds or loses any
    items = await user.items()
    assert nav.screen.run.finished and items == dict(nav.screen.run.haul)
    assert sum(items.values()) == sum(carried.values())


# ---- the brain games (in-window) -------------------------------------------------------------------------
from cococap.registry import get_registry as _reg  # noqa: E402

START_LUCK = _reg().economy.starting_luckbucks


async def test_games_dropdown_lists_every_game(db):
    nav, _ = await hub("games")
    options = [o.label for o in select_named(nav, "Choose a game").options]
    assert options == ["High-Low", "Blackjack", "Flashcard", "Unscramble", "Sequence", "Trivia"]


async def test_flashcard_round_trip_pays_luckbucks(db):
    nav, inter = await hub("games", tab="flashcard")
    await click(nav, inter, "Start")
    game = nav.screen.game
    assert "= ?" in all_text(nav) and len([b for b in buttons(nav) if b.label.lstrip("-").isdigit()]) == 4
    await find_button(nav, str(game.answer)).callback(inter)
    assert "Correct" in all_text(nav) and "luckbucks" in all_text(nav)
    user = await User.get(1)
    assert user.luckbucks > START_LUCK and user.purse == 1000
    await click(nav, inter, "Next card")
    wrong = next(o for o in nav.screen.game.options if o != nav.screen.game.answer)
    await find_button(nav, str(wrong)).callback(inter)
    assert "Not quite" in all_text(nav)


async def test_unscramble_uses_a_modal_answer(db):
    nav, inter = await hub("games", tab="unscramble")
    await click(nav, inter, "Start")
    word = nav.screen.game.word
    await find_button(nav, "Answer").callback(inter)
    modal = await submit(inter, word.upper())
    await modal.on_submit(fake_interaction())
    assert "Correct" in all_text(nav) and (await User.get(1)).luckbucks > START_LUCK


async def test_sequence_full_game_in_the_window(db):
    nav, inter = await hub("games", tab="sequence")
    nav.screen.pause = 0
    await click(nav, inter, "Easy")
    screen = nav.screen
    assert screen.phase == "recall" and screen.locked and "Repeat the pattern" in all_text(nav)
    assert find_button(nav, "Home").disabled
    inter.edit_original_response.assert_awaited()  # the animation frames
    await find_button(nav, emoji=screen.game.pattern[0]).callback(inter)  # round 1 done, round 2 shown
    assert screen.game.score == 1 and screen.phase == "recall"
    wrong = next(o for o in screen.game.options if o != screen.game.pattern[0])
    await find_button(nav, emoji=wrong).callback(inter)
    assert screen.phase == "over" and "Game over" in all_text(nav) and not screen.locked
    assert (await User.get(1)).luckbucks == START_LUCK + 1  # 1 element x easy
    await click(nav, inter, "Play again")
    assert screen.phase == "choose"


async def test_sequence_walking_away_still_pays_what_you_remembered(db):
    nav, inter = await hub("games", tab="sequence")
    nav.screen.pause = 0
    await click(nav, inter, "Medium")
    await find_button(nav, emoji=nav.screen.game.pattern[0]).callback(inter)
    nav.message = SimpleNamespace(edit=AsyncMock())
    await nav.on_timeout()
    assert (await User.get(1)).luckbucks == START_LUCK + 2  # score 1 x medium (2)


async def test_trivia_round_trip_and_outage_message(db, monkeypatch):
    from cococap.services import trivia as trivia_service

    raw = {"category": "science", "difficulty": "easy", "correctAnswer": "Mars", "incorrectAnswers": ["Venus", "Earth", "Pluto"],
           "question": {"text": "Red planet?"}}

    async def ok():
        return raw

    monkeypatch.setattr(trivia_service, "fetch_from_api", ok)
    nav, inter = await hub("games", tab="trivia")
    await click(nav, inter, "Start")
    assert "Red planet?" in all_text(nav)
    letter = trivia_service.LETTERS[nav.screen.game.answers.index("Mars")]
    await find_button(nav, letter).callback(inter)
    assert "Correct" in all_text(nav) and "✅" in all_text(nav)
    assert (await User.get(1)).luckbucks == START_LUCK + 3

    async def down():
        raise trivia_service.TriviaUnavailable("down")

    monkeypatch.setattr(trivia_service, "fetch_from_api", down)
    nav, inter = await hub("games", tab="trivia")
    with pytest.raises(trivia_service.TriviaUnavailable):
        await find_button(nav, "Start").callback(inter)


async def test_buttons_stay_attached_during_a_redraw_so_a_fast_second_click_is_not_dropped(db):
    """discord.py drops clicks on detached buttons ("View interaction referencing unknown view")."""
    nav, inter = await enter_mines()
    nav.screen.run.rng = Rig(0.99)
    old_dig = find_button(nav, "Dig")
    await old_dig.callback(inter)
    assert old_dig.view is nav  # it was replaced on screen, but must not be orphaned
    await old_dig.callback(inter)  # the second, stale click still works
    assert nav.screen.run.depth == 2


async def test_a_stale_dig_after_the_mine_ended_just_redraws(db):
    nav, inter = await enter_mines()
    run = nav.screen.run
    run.danger, run.rng = 80, Rig(0.0)  # Critical, and the dice say collapse
    stale = find_button(nav, "Dig")
    await stale.callback(inter)
    assert run.outcome == "collapse"
    await stale.callback(inter)  # arrives after the collapse: no error, no second settlement
    assert "collapsed" in all_text(nav)
    assert (await (await User.get(1)).skill("mining")).stats.lodes_mined == run.lodes


async def test_the_reactor_has_its_own_page_reachable_from_mining(db):
    user = await User.get(1)
    await user.add_xp("mining", User.level_to_xp(10) + 1)
    nav, inter = await hub("mining")
    await click(nav, inter, "Reactor")
    assert nav.screen.id == "reactor"
    text = all_text(nav)
    assert "Reactor Level 1" in text and "Auto-miner" in text and "Unlocks" in text
    assert "Sanity" not in text and "wyrmhole" not in text and "pressure" not in text  # no gem names, odds or pressure
    assert {b.label for b in buttons(nav)} >= {"Claim lodes", "Insert gems", "Prestige"}
    assert find_button(nav, "Back")  # Back returns to Mining
    await click(nav, inter, "Back")
    assert nav.screen.id == "mining" and "Insert gems" not in {b.label for b in buttons(nav)}


async def test_the_weathered_seed_has_its_emoji(db):
    nav, _ = await hub("shop")
    seed = get_registry().item("seed_dusty_dandelion")
    assert seed.emoji


# ---- the streamlined mine screen ---------------------------------------------------------------------------
async def test_the_mine_screen_is_short_and_the_legend_only_shows_on_request(db):
    nav, inter = await enter_mines()
    text = all_text(nav)
    assert len(text.splitlines()) <= 9  # header, risk, map, pack: not a wall of text
    for clutter in ("columns", "Braces:", "Digging here", "volatile", "wyrmhole"):
        assert clutter not in text
    assert "vent" not in text
    await click(nav, inter, "Tips")
    assert "vent" in all_text(nav) and "bomb" in all_text(nav)
    assert find_button(nav, "Hide tips").style == discord.ButtonStyle.primary  # the button shows it is switched on
    await click(nav, inter, "Hide tips")
    assert "vent" not in all_text(nav) and find_button(nav, "Tips").style == discord.ButtonStyle.secondary
    await click(nav, inter, "Tips")
    await find_button(nav, "Dig").callback(inter)
    assert "vent" in all_text(nav)  # still showing after other actions, until you hide it


async def test_the_bomb_button_only_appears_with_bombs_and_blasts_ten_rows(db):
    nav, inter = await enter_mines()
    assert not [b for b in buttons(nav) if b.label and b.label.startswith("Bomb")]
    user = await User.get(1)
    await user.add_item("tool_scarab_bomb", 2)
    await click(nav, inter, "Leave & bank")
    await continue_through(nav, inter)
    await click(nav, inter, "Mine again")
    nav.screen.run.rng = Rig(0.99)
    await click(nav, inter, "Bomb (2)")
    run = nav.screen.run
    assert run.depth == get_registry().mining.descent.bomb_layers and run.bombs == 1 and run.lodes >= 5 and "BOOM" in all_text(nav)
    assert await user.item_quantity("tool_scarab_bomb") == 1
    assert find_button(nav, "Bomb (1)") and not find_button(nav, "Bomb (1)").disabled


async def test_reaching_the_floor_shows_the_vault_and_banks_it(db):
    nav, inter = await enter_mines()
    run = nav.screen.run
    run.rng = Rig(0.99)
    run.depth = run.floor - 1
    await find_button(nav, "Dig").callback(inter)
    assert run.outcome == "floor" and "reached the vault" in all_text(nav)
    user = await User.get(1)
    for ore, quantity in get_registry().mining.descent.vault_ore.items():
        assert sum([await user.item_quantity(i) for i in (ore, f"{ore}_s1", f"{ore}_s2", f"{ore}_s3")]) >= quantity  # (a starrable ore may be starred)


# ---- the two-page home and the party ------------------------------------------------------------------------
async def test_the_first_page_is_short_and_the_rest_waits_on_more(db):
    nav, inter = await hub("home")
    text = all_text(nav)
    assert "Map" in text and "Skills" not in text and "Shop" not in text  # the Map replaces both (docs/plans/map-world.md)
    for moved in ("Games", "Stats", "Settings", "Trade"):
        assert moved not in text, moved
    assert "Party" not in text.split("Map")[0]  # (no party line unless the player is in a party)
    assert all(name in text for name in ("Check-in", "Inventory", "Pets"))  # the main things are sections, one Open button each
    assert {b.label for b in buttons(nav)} >= {"Party", "More", "Player", "Ranks"}  # one row of smaller things at the bottom
    assert len(text.splitlines()) <= 16  # (five main sections: a title and a line each)
    await click(nav, inter, "More")
    assert nav.screen.id == "more"
    text = all_text(nav)
    assert all(name in text for name in ("Trade", "Games", "Settings"))
    await click(nav, inter, "Back")
    assert nav.screen.id == "home"


async def test_each_more_page_entry_opens_its_screen(db):
    from cococap.screens.home import MORE_LINKS

    for index, expected in enumerate(MORE_LINKS):
        nav, inter = await hub("more")
        sections = [c for c in nav.walk_children() if isinstance(c, ui.Section)]
        await sections[index].accessory.callback(inter)
        assert nav.screen.id == expected


async def test_check_in_lights_up_when_something_is_ready(db):
    nav, _ = await hub("home")
    assert check_in_open_button(nav).style == discord.ButtonStyle.success  # a fresh player can work/daily


async def test_home_shows_your_party_with_names_and_a_crown(db):
    from cococap.services.party import Party

    nav, _ = await hub("home")
    assert "Party:" not in all_text(nav)
    party = await Party.create(1)
    for uid in (2, 3, 4, 5, 6):
        await party.add_member(uid)
    nav, _ = await hub("home")
    text = all_text(nav)
    assert "tester 👑" in text and "user2" in text and "user4" in text
    assert "user5" not in text and "+2 more" in text  # a long roster is shortened
    assert "<@" not in text  # names, never mentions (no pings)


async def test_party_screen_creates_lists_and_disbands(db):
    from cococap.services.party import Party

    nav, inter = await hub("party")
    assert "Party:" not in all_text(nav)
    await click(nav, inter, "Create party")
    assert (await Party.for_user(1)).is_owner(1) and "Party #" in all_text(nav) and "(you)" in all_text(nav)
    assert [c for c in nav.walk_children() if isinstance(c, ui.UserSelect)]  # the leader can invite
    await click(nav, inter, "Disband party")
    assert await Party.for_user(1) is None and "not in a party" in all_text(nav)


async def test_party_members_can_leave_but_a_leader_with_a_team_must_disband(db):
    from cococap.errors import CustomError
    from cococap.services.party import Party

    party = await Party.create(2)
    await party.add_member(1)
    nav, inter = await hub("party", user_id=1)
    assert not [c for c in nav.walk_children() if isinstance(c, ui.UserSelect)]  # only the leader invites
    await click(nav, inter, "Leave party")
    assert await Party.for_user(1) is None and (await Party.for_user(2)).members == [2]
    await party.add_member(3)
    with pytest.raises(CustomError, match="leader"):  # the leader can't walk out on a team
        await (await Party.for_user(2)).leave(2)


async def test_inviting_uses_the_party_rules_and_posts_nothing_in_the_chat(db):
    from cococap.errors import CustomError
    from cococap.services import party_invites
    from cococap.services.party import Party

    await Party.create(1)
    nav, inter = await hub("party")
    invite = next(c for c in nav.walk_children() if isinstance(c, ui.UserSelect))
    friend = SimpleNamespace(id=9, bot=False)
    invite._values = [friend]
    inter.response.send_message.reset_mock()
    await invite.callback(inter)
    assert party_invites.pending_for(9) is not None and party_invites.pending_for(9).inviter_id == 1
    inter.response.send_message.assert_not_called()  # no Join/Decline message in the channel: it is on their Party page
    assert "Invited" in all_text(nav)
    for bad, message in ((SimpleNamespace(id=1, bot=False), "already here"), (SimpleNamespace(id=7, bot=True), "Bots")):
        invite._values = [bad]
        with pytest.raises(CustomError, match=message):
            await invite.callback(inter)
    assert party_invites.pending_for(7) is None and party_invites.pending_for(1) is None


# ---- farming -------------------------------------------------------------------------------------------------------
FRIDAY = 1_794_571_200  # 2026-11-13 12:00 UTC
MARKET_OPEN = FRIDAY - 12 * 3600 + get_registry().farming.market.opens[0] * 3600 + 60  # a minute after the market opens


async def ripen(user, plot=1, seed="seed_apple"):
    def set_plot(m):
        p = getattr(m.farm, f"plot_{plot}")
        p.crop_id, p.can_harvest = seed, True

    await user.update_skill("farming", set_plot)


async def test_farm_opens_from_the_map_and_shows_the_grid(db):
    user = await User.get(1)
    await go_to_area(user, get_registry().areas.host_areas("farming")[0])
    nav, inter = await hub("map")
    await open_row(nav, inter, "Farming")
    assert nav.screen.id == "farm"
    text = all_text(nav)
    assert "Rain" in text and "Blessings" in text and "Nothing is growing" in text
    labels = [b.label for b in buttons(nav)]
    assert "1 Plant" in labels and labels.count("Buy plot") == 9 - get_registry().farming.free_plots  # the free plots are yours, the rest are locked


async def test_planting_from_the_farm_uses_the_selected_seed(db):
    user = await User.get(1)
    await user.add_item("seed_apple", 2)
    nav, inter = await hub("farm")
    assert [s for s in selects(nav) if s.placeholder == "Seed to plant"]
    have = await user.item_quantity("seed_apple")  # (the 2 plus the free starter seeds)
    await click(nav, inter, "1 Plant")
    assert await user.item_quantity("seed_apple") == have - 1
    assert "Planted Apple Seed in plot 1" in all_text(nav)
    assert any(b.label.startswith("1 ·") and b.disabled for b in buttons(nav))  # now shows its progress


async def test_planting_without_a_seed_says_so(db):
    await (await User.get(1)).update_skill("farming", lambda m: setattr(m, "starter_given", True))  # (a farmer who used theirs up)
    nav, inter = await hub("farm")
    await click(nav, inter, "1 Plant")
    assert "no seeds" in all_text(nav)


async def test_harvesting_a_ripe_plot_from_the_farm(db):
    user = await User.get(1)
    await ripen(user)
    nav, inter = await hub("farm")
    assert "ready" in all_text(nav)
    await click(nav, inter, "1 Harvest")
    assert nav.screen.id == "result" and "You got" in all_text(nav) and await user.item_quantity("crop_apple") >= 10
    assert find_button(nav, "Back to the farm") and (await user.skill("farming")).xp > 0
    await click(nav, inter, "Back to the farm")
    assert nav.screen.id == "farm"
    assert "1 Plant" in [b.label for b in buttons(nav)]  # the plot is empty again


async def test_harvest_all_and_plant_all(db):
    user = await User.get(1)
    await user.update_skill("farming", lambda m: setattr(m, "starter_given", True))  # (no free seeds mixed in)
    await open_all_zones(user)  # lemon is zone 2's crop
    await user.add_item("key_land_deed", 1)
    await ripen(user, 1)
    nav, inter = await hub("farm")
    await click(nav, inter, "Buy plot")
    free = get_registry().farming.free_plots
    assert f"bought plot {free + 1}" in all_text(nav)
    await user.add_item("seed_lemon", 5)
    nav, inter = await hub("farm")
    await click(nav, inter, "Harvest all")
    assert "You got" in all_text(nav)
    await click(nav, inter, "Back to the farm")
    await click(nav, inter, "Plant all")
    assert await user.item_quantity("seed_lemon") == 5 - (free + 1)  # every empty plot took one seed
    assert find_button(nav, "Plant all").disabled  # nothing left to plant into


async def test_buying_a_plot_needs_a_land_deed(db):
    nav, _ = await hub("farm")
    assert all(b.disabled for b in buttons(nav) if b.label == "Buy plot")
    user = await User.get(1)
    await user.add_item("key_land_deed", 1)
    nav, inter = await hub("farm")
    await click(nav, inter, "Buy plot")
    assert await user.item_quantity("key_land_deed") == 0 and labels_count(nav, "Buy plot") == 8 - get_registry().farming.free_plots


def labels_count(nav, label):
    return [b.label for b in buttons(nav)].count(label)


async def test_market_is_locked_until_level_five_then_follows_the_calendar(db, monkeypatch):
    nav, inter = await hub("farm")
    await click(nav, inter, "Market")
    assert nav.screen.id == "market" and "level 5" in all_text(nav)
    user = await User.get(1)
    await user.add_xp("farming", User.level_to_xp(5) + 1)
    await user.add_item("crop_apple", 10)
    clock = SimpleNamespace(time=lambda: MARKET_OPEN)
    monkeypatch.setattr("cococap.screens.market.time", clock)
    monkeypatch.setattr("cococap.services.farming.time", clock)
    nav, inter = await hub("market")
    text = all_text(nav)
    assert "Open" in text and "+50%" in text and find_button(nav, "Deposit blessings")
    before = (await User.get(1)).purse
    await click(nav, inter, next(b.label for b in buttons(nav) if b.label.startswith("Sell all")))
    assert (await User.get(1)).purse > before and await user.item_quantity("crop_apple") == 0
    assert "Sold 10 crop(s)" in all_text(nav)


async def test_market_is_closed_outside_its_hours(db, monkeypatch):
    user = await User.get(1)
    await user.add_xp("farming", User.level_to_xp(5) + 1)
    await user.add_item("crop_apple", 3)
    clock = SimpleNamespace(time=lambda: FRIDAY - 12 * 3600)  # midnight UTC, closed
    monkeypatch.setattr("cococap.screens.market.time", clock)
    monkeypatch.setattr("cococap.services.farming.time", clock)
    nav, _ = await hub("market")
    assert "Closed" in all_text(nav)
    assert all(b.disabled for b in buttons(nav) if b.label.startswith("Sell all") or b.label == "Deposit blessings")


async def test_depositing_blessings_from_the_market(db, monkeypatch):
    user = await User.get(1)
    await user.add_xp("farming", User.level_to_xp(5) + 1)
    await user.update_skill("farming", lambda m: setattr(m, "rain_god_blessings", 3))
    clock = SimpleNamespace(time=lambda: MARKET_OPEN)
    monkeypatch.setattr("cococap.screens.market.time", clock)
    monkeypatch.setattr("cococap.services.farming.time", clock)
    nav, inter = await hub("market")
    await click(nav, inter, "Deposit blessings")
    assert "Deposited 3 blessing(s)" in all_text(nav)
    assert (await user.skill("farming")).rain_god_blessings == 0


# ---- the payload Discord would really receive ------------------------------------------------------------------
# Component types: 1 action row, 2 button, 3/5/6/7/8 menus, 9 section, 10 text, 11 thumbnail, 12 gallery, 13 file,
# 14 separator, 17 container. The fake interactions used elsewhere never send anything, so they can't see a menu
# placed where Discord refuses it (that crashed /play -> Party and Farm once).
TOP_LEVEL = {1, 9, 10, 12, 13, 14, 17}
IN_CONTAINER = {1, 9, 10, 12, 13, 14}
IN_ROW = {2, 3, 5, 6, 7, 8}
SECTION_ACCESSORY = {2, 11}


def check_payload(components) -> None:
    for top in components:
        assert top["type"] in TOP_LEVEL, top["type"]
        for child in top.get("components", []) if top["type"] == 17 else []:
            assert child["type"] in IN_CONTAINER, f"type {child['type']} directly inside a container"
            if child["type"] == 1:
                assert child["components"] and all(c["type"] in IN_ROW for c in child["components"])
                menus = [c for c in child["components"] if c["type"] != 2]
                assert len(child["components"]) <= 5 and (not menus or len(child["components"]) == 1)  # a menu fills its row
            if child["type"] == 9:
                assert child["accessory"]["type"] in SECTION_ACCESSORY


async def stock_the_player(user):
    from cococap.services.party import Party

    for item, quantity in (("seed_apple", 3), ("seed_hot_pepper", 2), ("key_land_deed", 2), ("tool_scarab_bomb", 2), ("crop_apple", 4),
                           ("key_gemstone_sanity", 1), ("material_copper_ore", 50), ("material_iron_ore", 9)):
        await user.add_item(item, quantity)
    await user.give_instance("tool_pickaxe_rookie")
    from cococap.services.equipment import equip

    await equip(user, "foraging", (await user.give_instance("tool_axe_starter")).id)
    await user.add_xp("mining", User.level_to_xp(10) + 1)
    await user.add_xp("farming", User.level_to_xp(5) + 1)
    await ripen(user, 1)
    party = await Party.create(user.id)
    await party.add_member(2)


@pytest.mark.parametrize("screen_id", list(SCREENS))
async def test_every_screen_payload_obeys_discords_nesting_rules_for_a_stocked_player(db, screen_id, monkeypatch):
    await stock_the_player(await User.get(1))
    clock = SimpleNamespace(time=lambda: MARKET_OPEN)
    monkeypatch.setattr("cococap.screens.market.time", clock)
    monkeypatch.setattr("cococap.services.farming.time", clock)
    nav, _ = await hub(screen_id)
    check_payload(nav.to_components())


async def test_the_payload_check_really_rejects_a_menu_outside_an_action_row(db):
    nav, _ = await hub("party")
    bad = nav.to_components()
    bad[0]["components"].append({"type": 5})  # what the Party screen used to do
    with pytest.raises(AssertionError, match="directly inside a container"):
        check_payload(bad)


async def test_live_screens_are_valid_too(db):
    await stock_the_player(await User.get(1))
    nav, inter = await enter_mines()
    check_payload(nav.to_components())
    await click(nav, inter, "Tips")
    check_payload(nav.to_components())
    farm, _ = await hub("farm")
    check_payload(farm.to_components())


# ---- foraging ---------------------------------------------------------------------------------------------------
from cococap.services import foraging as foraging_service  # noqa: E402

OPEN_HOUR = 490_000 * 3600 + 60  # a minute into an hour: the community tree is standing


# a smithed axe: the starter template with three high-tier parts (the old upgrade chain is gone)
SMITHED_PARTS = {"base": {"tier": 4, "trait": None}, "trim": {"tier": 4, "trait": None}, "accent": {"tier": 4, "trait": None}}


async def axe_power(user):
    """The power the player's equipped foraging axe really swings with (a smithed one is not the bare template)."""
    from cococap.services.equipment import effective_stats

    return effective_stats(await user.equipped_instance("foraging"), get_registry()).power


async def with_axe(user_id=1, flags=(), template="tool_axe_starter"):
    from cococap.services.equipment import add_enchant, equip

    user = await User.get(user_id)
    if template == "smithed":
        axe = await user.give_instance("tool_axe_starter", parts=SMITHED_PARTS, quality="Crude")
    else:
        axe = await user.give_instance(template)
    await equip(user, "foraging", axe.id)
    if "soloist" in flags:
        await add_enchant(user, axe.id, "soloist")
    return user


def freeze_time(monkeypatch, now=OPEN_HOUR, good_chops=False):
    """Fix the clock, and make chopping predictable: no good chops unless asked for."""
    monkeypatch.setattr("cococap.screens.forage.new_rng", lambda: Rig(0.0 if good_chops else 0.99))
    plain = foraging_service.Spot  # every spot is a plain one, so damage is predictable
    monkeypatch.setattr(plain, "pick", classmethod(lambda cls, rules, rng, bias=0.0, exclude=None, special_mult=1.0, private=True: cls("Plain", 1.0)))
    clock = SimpleNamespace(time=lambda: now)
    for target in ("cococap.screens.forage.time", "cococap.services.foraging.time"):
        monkeypatch.setattr(target, clock)


async def open_row(nav, inter, title):
    """Press the Open button of the Map row whose heading names `title`."""
    row_ = next(c for c in nav.walk_children() if isinstance(c, ui.Section) and isinstance(c.accessory, ui.Button)
                and title in " ".join(getattr(t, "content", "") for t in c.children))
    await row_.accessory.callback(inter)


async def test_foraging_opens_from_the_map(db):
    user = await User.get(1)
    await go_to_area(user, get_registry().areas.host_areas("foraging")[0])
    nav, inter = await hub("map")
    await open_row(nav, inter, "Foraging")
    assert nav.screen.id == "forage"


async def test_without_an_axe_foraging_says_how_to_get_one(db, monkeypatch):
    freeze_time(monkeypatch)
    nav, _ = await hub("forage")
    assert "need an axe" in all_text(nav)
    assert find_button(nav, "Chop a tree").disabled and find_button(nav, "Join the community tree").disabled


async def test_chopping_a_private_tree_to_the_ground_pays_out(db, monkeypatch):
    freeze_time(monkeypatch)
    user = await with_axe()
    nav, inter = await hub("forage")
    await click(nav, inter, "Chop a tree")
    assert nav.screen.tab == "own" and "hp" in all_text(nav)
    nav.screen.tree = foraging_service.Tree(1, 1, 1)  # a one-chop tree, so the test is short
    await chop(nav, inter)
    assert nav.screen.id == "result" and nav.screen.origin.reward is not None and "TIMBER" in all_text(nav)
    assert (await user.skill("foraging")).stats.trees_chopped == 1 and (await user.skill("foraging")).xp > 0  # (it pays xp and drops, not bits)
    await click(nav, inter, "Another tree")
    assert nav.screen.tab == "own" and nav.screen.reward is None and nav.screen.tree.hp == nav.screen.tree.max_hp
    await click(nav, inter, "Leave")
    assert nav.screen.id == "forage"


async def test_a_second_chop_click_on_a_fallen_tree_does_not_pay_twice(db, monkeypatch):
    freeze_time(monkeypatch)
    await with_axe()
    nav, inter = await hub("trees", tab="own", tree=foraging_service.Tree(1, 1, 1))
    stale = find_button(nav, "Overhead")
    await stale.callback(inter)
    purse = (await User.get(1)).purse
    await stale.callback(inter)
    assert (await User.get(1)).purse == purse


async def test_heavy_trees_are_slower_for_a_lone_chopper_and_soloist_fixes_it(db, monkeypatch):
    freeze_time(monkeypatch)
    heavy = get_registry().foraging.heavy_zone
    await with_axe(1, template="smithed")
    nav, _ = await hub("trees", tab="own", tree=foraging_service.Tree(heavy, 100, 100))
    assert "Heavy tree" in all_text(nav)
    await with_axe(2, flags=("soloist",), template="smithed")
    nav, _ = await hub("trees", tab="own", tree=foraging_service.Tree(heavy, 100, 100), user_id=2)
    assert "Heavy tree" not in all_text(nav)


@pytest.mark.world
async def test_you_can_pick_a_zone_you_have_unlocked(db, monkeypatch):
    freeze_time(monkeypatch)
    from cococap.services import areas, community

    monkeypatch.setattr(areas, "rotating_location", lambda reg=None, day=None: None)  # no bonus spot today
    user = await with_axe()
    first = get_registry().areas.host_areas("foraging")[0]  # stand where foraging opens
    await community.update(areas._key(user.id), areas._DEFAULT, lambda d: d.update(tier=first, current=first, highest=first))
    nav, _ = await hub("forage")
    assert not [s for s in selects(nav) if s.placeholder.startswith("Where to chop")]  # only one forest so far
    # every forest's level is met, but this area only holds foraging's first two forests
    await user.add_xp("foraging", User.level_to_xp(get_registry().areas.location_levels[-1]) + 1)
    nav, inter = await hub("forage")
    menu = select_named(nav, "Where to chop")
    expected = [str(n) for n in range(1, LOCATIONS_PER_AREA + 1)]
    assert [o.value for o in menu.options] == expected and nav.screen.zone == int(expected[-1])
    await choose(nav, inter, menu, expected[0])
    assert nav.screen.zone == 1


async def test_two_players_chop_the_community_tree_together(db, monkeypatch):
    freeze_time(monkeypatch)
    alice, bob = await with_axe(1), await with_axe(2)
    a_nav, a_inter = await hub("forage")
    b_nav, b_inter = await hub("forage", user_id=2)
    assert "Community tree" in all_text(a_nav)
    await click(a_nav, a_inter, "Join the community tree")
    await click(b_nav, b_inter, "Join the community tree")
    assert a_nav.screen.tab == "grove" and b_nav.screen.tab == "grove"
    await chop(a_nav, a_inter)
    await chop(a_nav, a_inter)
    await chop(b_nav, b_inter)
    tree = await foraging_service.community_tree(alice, OPEN_HOUR)
    power = get_registry().item("tool_axe_starter").tool.power
    assert tree.hp == tree.max_hp - 3 * power and tree.choppers == 2
    assert f"**{2 * power:,}** hp" in all_text(a_nav) and f"**{power:,}** hp" in all_text(b_nav)  # each sees their own share
    assert "**2** chopper" in all_text(b_nav)  # and the panel reads the latest total when it redraws


async def test_the_community_panel_refreshes_itself_so_you_see_others_work(db, monkeypatch):
    import asyncio

    freeze_time(monkeypatch)
    watcher, worker = await with_axe(1), await with_axe(2)
    nav, _ = await hub("trees", tab="grove")
    nav.screen.refresh_every = 0.02
    nav._restart_ticker()
    before = all_text(nav)
    await foraging_service.chop_community(worker, 10, OPEN_HOUR)  # somebody else chops; the watcher does nothing
    await asyncio.sleep(0.2)
    assert nav.message.edit.await_count >= 2  # it redrew on its own...
    assert all_text(nav) != before and "**1** chopper" in all_text(nav)  # ...and shows the other player's chops
    await nav.stop_ticker()


async def test_the_self_refresh_stops_when_you_leave_the_screen(db, monkeypatch):
    import asyncio

    freeze_time(monkeypatch)
    await with_axe()
    nav, inter = await hub("trees", tab="grove")
    nav.screen.refresh_every = 0.02
    nav._restart_ticker()
    await click(nav, inter, "Leave")
    assert nav.screen.id == "forage"
    await asyncio.sleep(0.1)
    count = nav.message.edit.await_count
    await asyncio.sleep(0.1)
    assert nav.message.edit.await_count == count and nav._ticker is None


async def test_felling_the_community_tree_pays_everyone_from_their_own_panel(db, monkeypatch):
    freeze_time(monkeypatch)
    alice, bob = await with_axe(1), await with_axe(2)
    tree = await foraging_service.community_tree(alice, OPEN_HOUR)
    await foraging_service.chop_community(alice, tree.max_hp // 2, OPEN_HOUR)
    nav, inter = await hub("trees", tab="grove", user_id=2)
    await foraging_service.chop_community(bob, tree.max_hp - tree.max_hp // 2, OPEN_HOUR)  # bob's chop fells it
    await nav.screen.refresh(inter)
    assert nav.screen.id == "result" and "TIMBER" in all_text(nav) and (await bob.skill("foraging")).xp > 0  # bob's share arrived (xp and drops: chopping pays no bits)
    await continue_through(nav, inter, "Back to foraging")
    assert nav.screen.id == "forage" and "felled" in all_text(nav)
    nav_a, _ = await hub("forage", user_id=1)  # alice returns later and finds hers too
    assert nav_a.screen.id == "result" and "TIMBER" in all_text(nav_a) and (await (await User.get(1)).skill("foraging")).xp > 0


async def test_the_tree_falling_over_unfinished_ends_the_panel_gracefully(db, monkeypatch):
    freeze_time(monkeypatch)
    user = await with_axe()
    nav, inter = await hub("trees", tab="grove")
    await chop(nav, inter)
    freeze_time(monkeypatch, OPEN_HOUR + 40 * 60)  # 40 minutes in: it fell over
    await nav.screen.refresh(inter)
    assert nav.screen.id == "result" and "fell over" in all_text(nav)  # the consolation arrives on its own page
    await click(nav, inter, "Back to foraging")
    text = all_text(nav)
    assert nav.screen.id == "forage" and "next one grows" in text


async def test_home_only_says_whether_check_in_is_ready_and_the_timers_live_on_the_check_in_page(db):
    home, _ = await hub("home")
    text = all_text(home)
    assert "✅ Check-in ready" in text
    for timer_clutter in ("Work", "Daily", "Weekly", "⏳"):
        assert timer_clutter not in text
    nav, inter = await hub("checkin")
    await click(nav, inter, "Claim")  # work
    await click(nav, inter, "Claim")  # daily
    await click(nav, inter, "Claim")  # weekly
    home, _ = await hub("home")
    assert "⏳ Check-in not ready yet" in all_text(home) and "Work" not in all_text(home)
    assert check_in_open_button(home).style == discord.ButtonStyle.primary  # no longer lit
    assert [b for b in buttons(nav) if b.label and b.label.endswith(("h", "m")) and b.disabled]  # timers: on the page


async def test_a_spot_wears_out_and_moves_on_by_itself_and_a_wrong_style_only_glances_off(db, monkeypatch):
    freeze_time(monkeypatch)
    user = await with_axe(template="smithed")
    power = await axe_power(user)
    nav, inter = await hub("trees", tab="own", tree=foraging_service.Tree(1, 1_000_000, 1_000_000))
    rules = get_registry().foraging
    right = nav.screen.spot.stance(rules)
    wrong = next(letter for letter in "osu" if letter != right)
    await click(nav, inter, foraging_service.STANCES[wrong][0])
    assert nav.screen.tree.hp == 1_000_000 - round(power * rules.chopping.wrong_stance_factor) and "glanced off" in all_text(nav)
    assert 0 < nav.screen.spot.wear and "crossed off" in all_text(nav)
    wear = nav.screen.spot.wear
    for _ in range(int(1 / wear) + 1):  # keep chopping until the spot is used up
        await chop(nav, inter)
    assert nav.screen.spot.wear < 1  # it wore out on the way and was renewed (a spot is never left at 100%)
    skill = await user.skill("foraging")
    assert skill.styles["plain"] == right.upper()  # the right style was learned on the way


async def test_a_good_chop_does_extra_damage_and_says_so(db, monkeypatch):
    freeze_time(monkeypatch, good_chops=True)
    user = await with_axe(template="smithed")
    power = await axe_power(user)
    nav, inter = await hub("trees", tab="own", tree=foraging_service.Tree(1, 10_000, 10_000))
    await chop(nav, inter)
    bonus = round(power * (1 + RULES_CHOP.good_chop_bonus))
    assert "Good chop" in all_text(nav) and nav.screen.tree.hp == 10_000 - bonus
    freeze_time(monkeypatch, good_chops=False)
    nav2, inter2 = await hub("trees", tab="own", tree=foraging_service.Tree(1, 10_000, 10_000))
    await chop(nav2, inter2)
    assert "Good chop" not in all_text(nav2) and nav2.screen.tree.hp == 10_000 - power


async def test_the_community_tree_has_the_same_spot_and_wear(db, monkeypatch):
    freeze_time(monkeypatch)
    user = await with_axe(template="smithed")
    power = await axe_power(user)
    nav, inter = await hub("trees", tab="grove")
    assert "left (about" in all_text(nav) and "per swing" in all_text(nav)
    await chop(nav, inter, zone=3)
    nav.screen.spot.wear = 0.9
    await chop(nav, inter, zone=3)
    worn = (await foraging_service.community_tree(user, OPEN_HOUR)).yours
    assert worn < 2 * power  # the second chop, on a worn spot, did less than a fresh one would have


RULES_CHOP = get_registry().foraging.chopping


async def test_every_leaderboard_says_what_it_counts(db):
    from cococap.exts.economy.top import TopCategories, leaderboard_view

    user = await User.get(1)
    await set_columns(user, purse=1_250, luckbucks=40)
    await user.inc_stat("drops_claimed", 3)
    for skill in ("farming", "foraging", "fishing", "mining", "combat"):
        await user.add_xp(skill, 300)
    expected = {"bits": "1,250 bits", "luckbucks": "40 luckbucks", "drops": "3 drops claimed"}
    for category in TopCategories:
        board, _, _ = await leaderboard_view(category, 1)
        if category.key.startswith("skill:"):
            assert "Lv 2 (300 xp)" in board, (category, board)
        else:
            assert expected[category.value] in board, (category, board)


async def test_the_house_earns_luckbucks_not_bits_on_the_boards(db):
    from cococap.constants import BOT_ID
    from cococap.exts.economy.top import TopCategories, leaderboard_view

    house = await User.get(BOT_ID)
    await set_columns(house, purse=999, luckbucks=1_234)
    _, bits_line, bits_footer = await leaderboard_view(TopCategories.BITS, 1)
    assert "bits in the economy" in bits_line and bits_footer is None  # no "the house has made N bits"
    _, _, luck_footer = await leaderboard_view(TopCategories.LUCKBUCKS, 1)
    assert luck_footer == "The house has made: 1,234 luckbucks"
    nav, inter = await hub("player", tab="top")
    assert "house" not in all_text(nav).lower()
    await choose(nav, inter, select_named(nav, "Pick a leaderboard"), "luckbucks")
    assert "The house has made: 1,234 luckbucks" in all_text(nav)


# ---- lag: a failed answer must not strand the player ---------------------------------------------------------------
def _http_error(cls, status, code, message):
    return cls(SimpleNamespace(status=status, reason=message), {"code": code, "message": message})


async def test_a_click_acknowledged_too_late_still_updates_the_panel(db):
    nav, inter = await hub("home")
    expired = _http_error(discord.NotFound, 404, 10062, "Unknown interaction")
    inter.response.edit_message = AsyncMock(side_effect=expired)
    nav.message.edit.reset_mock()
    await nav.show(inter, "shop")  # Discord refuses our answer ("this interaction failed")...
    assert nav.screen.id == "shop"
    nav.message.edit.assert_awaited_once_with(view=nav, attachments=[])  # ...so the message is edited directly instead


async def test_an_already_answered_click_also_falls_back(db):
    nav, inter = await hub("home")
    inter.response.edit_message = AsyncMock(side_effect=discord.InteractionResponded(inter))
    nav.message.edit.reset_mock()
    await nav.refresh(inter)
    nav.message.edit.assert_awaited_once_with(view=nav, attachments=[])


async def test_a_real_error_is_not_swallowed_by_the_fallback(db):
    nav, inter = await hub("home")
    bad = _http_error(discord.HTTPException, 400, 50035, "Invalid Form Body")
    inter.response.edit_message = AsyncMock(side_effect=bad)
    nav.message.edit.reset_mock()
    with pytest.raises(discord.HTTPException):
        await nav.refresh(inter)
    nav.message.edit.assert_not_awaited()  # a broken layout would just fail again: tell the developer, not the player


async def test_if_the_fallback_fails_too_the_original_error_surfaces(db):
    nav, inter = await hub("home")
    inter.response.edit_message = AsyncMock(side_effect=_http_error(discord.NotFound, 404, 10062, "Unknown interaction"))
    nav.message.edit = AsyncMock(side_effect=_http_error(discord.NotFound, 404, 10008, "Unknown Message"))
    with pytest.raises(discord.NotFound):
        await nav.refresh(inter)


async def test_a_redraw_never_queues_up_behind_a_click_so_the_next_click_is_not_delayed(db, monkeypatch):
    import asyncio

    from cococap.ui import nav as nav_module

    nav, inter = await hub("home")
    screen = nav.screen

    async def slow_edit(**kwargs):
        await asyncio.sleep(30)

    nav.message.edit = slow_edit
    monkeypatch.setattr(nav_module, "TICK_EDIT_TIMEOUT", 0.2)
    await nav._lock.acquire()  # a click is being handled
    ticker = asyncio.create_task(nav._tick(screen, 0.01))
    await asyncio.sleep(0.1)  # the redraw is due now, but must not line up for the lock
    nav._lock.release()
    # the player's NEXT click gets the lock at once: nothing was queued ahead of it
    await asyncio.wait_for(nav._lock.acquire(), 0.005)
    nav._lock.release()
    ticker.cancel()
    await asyncio.gather(ticker, return_exceptions=True)


async def test_a_redraw_stuck_on_a_rate_limit_gives_the_lock_back_after_a_short_wait(db, monkeypatch):
    import asyncio

    from cococap.ui import nav as nav_module

    nav, inter = await hub("home")

    async def stuck_edit(**kwargs):
        await asyncio.sleep(30)

    nav.message.edit = stuck_edit
    monkeypatch.setattr(nav_module, "TICK_EDIT_TIMEOUT", 0.05)
    ticker = asyncio.create_task(nav._tick(nav.screen, 0.01))
    await asyncio.sleep(0.03)  # the redraw is now stuck inside its edit, holding the lock...
    await asyncio.wait_for(nav._lock.acquire(), 1.0)  # ...but a click only has to wait out the short timeout
    nav._lock.release()
    ticker.cancel()
    await asyncio.gather(ticker, return_exceptions=True)


# ---- the result page: one screen after a win or a loss ------------------------------------------------------------
async def test_a_result_page_shows_what_happened_and_locks_the_menu_until_you_choose(db):
    from cococap.ui import Result

    nav, inter = await hub("home")
    calls = []

    async def again(interaction):
        calls.append("again")
        await nav.screen.refresh(interaction, "round two")

    nav.screen.result = Result("You won!", ["**+5** bits", "a shiny thing"], emoji="🏆", again=again, again_label="Go again")
    await nav.refresh(inter)
    assert nav.screen.id == "result" and "You won!" in all_text(nav) and "a shiny thing" in all_text(nav)
    assert find_button(nav, "Home").disabled and find_button(nav, "Back").disabled  # you must look, then choose
    await click(nav, inter, "Go again")
    assert calls == ["again"] and nav.screen.id == "home" and "round two" in all_text(nav)  # back on the page it came from
    nav.screen.result = Result("Lost!", ["too bad"])
    await nav.refresh(inter)
    assert not [b for b in buttons(nav) if b.label == "Again"]  # nothing to repeat: just Continue
    await click(nav, inter, "Continue")
    assert nav.screen.id == "home"


async def test_the_result_page_is_not_a_screen_you_can_navigate_to_or_a_dead_end(db):
    from cococap.ui import Result

    assert "result" not in SCREENS
    nav, inter = await hub("home")
    nav.screen.result = Result("Done", ["ok"], back=None)
    await nav.refresh(inter)
    await click(nav, inter, "Continue")
    assert nav.screen.id == "home"
    nav.to_components()


async def test_a_result_that_turns_up_on_its_own_still_gets_its_redraw_timer(db):
    import asyncio

    from cococap.ui import Result

    nav, inter = await hub("home")
    state = {"n": 0}

    def live():
        state["n"] += 1
        return ([f"tick {state['n']}"], state["n"] < 3)

    nav.screen.result = Result("Numbers", ["hold on"], live=live)
    await nav.refresh(inter)
    assert nav.screen.refresh_every and "tick 1" in all_text(nav)
    await asyncio.sleep(0.05)
    await nav.stop_ticker()


async def test_a_result_that_appears_while_nobody_clicked_swaps_the_page_by_itself(db, monkeypatch):
    import asyncio

    from cococap.ui import Result, nav as nav_module

    nav_, inter = await hub("home")
    screen = nav_.screen
    monkeypatch.setattr(nav_module, "TICK_EDIT_TIMEOUT", 1.0)
    screen.result = Result("Happened on its own", ["a timer ran out"])
    ticker = asyncio.create_task(nav_._tick(screen, 0.01))
    await asyncio.sleep(0.1)
    assert nav_.screen.id == "result" and "a timer ran out" in all_text(nav_)
    ticker.cancel()
    await asyncio.gather(ticker, return_exceptions=True)
    await nav_.stop_ticker()


async def test_leaving_a_result_page_idle_still_abandons_the_screen_it_came_from(db):
    from cococap.ui import Result

    nav, inter = await hub("home")
    abandoned = []

    async def on_abandon():
        abandoned.append(True)

    nav.screen.on_abandon = on_abandon
    nav.screen.result = Result("x", ["y"])
    await nav.refresh(inter)
    await nav.screen.on_abandon()
    assert abandoned == [True]


# ---- what the home page and the skills page no longer show -----------------------------------------------------------------
async def test_home_has_no_level_no_progress_button_and_no_picture(db):
    nav, _ = await hub("home")
    text = all_text(nav)
    assert "Coconut Level" not in text and "Progress" not in {b.label for b in buttons(nav)}
    assert not [c for c in nav.walk_children() if isinstance(c, ui.Thumbnail)]
    assert "tester" in text and "Check-in" in text  # your name, rank, balances and check-in are still there


async def test_the_map_shows_only_the_skills_this_area_has(db):
    reg = get_registry()
    user = await User.get(1)
    for index, area in enumerate(reg.areas.areas):
        await go_to_area(user, index)
        nav, _ = await hub("map")
        text = all_text(nav)
        for skill in ("mining", "fishing", "foraging", "farming", "combat"):
            assert ("### " in text and skill.title() in text) == (skill in area.skills), (area.id, skill)
        assert "Smithing" not in text  # the forge lives on the Inventory page


async def test_a_scarab_can_turn_up_after_any_mine_and_never_says_level_six(db, monkeypatch):
    from cococap.services import mining as mining_service

    monkeypatch.setattr(mining_service, "scarab_appears", lambda rules, rng: True)
    for how in ("left", "collapse", "wyrmhole", "floor"):
        nav, inter = await enter_mines()
        run = nav.screen.run
        run.outcome = how
        await nav.screen._end(None)
        await nav.screen.refresh(inter)
        await continue_through(nav, inter)
        assert nav.screen.origin.challenge is not None, how
        text = all_text(nav)
        assert "scarab" in text and "level 6" not in text.lower() and "reward you" in text, how


async def test_the_scarab_gives_you_more_time_than_it_used_to(db):
    import random as _random

    from cococap.services.mining import make_scarab

    rules = get_registry().mining
    assert make_scarab(["lantern"], rules, _random.Random(1)).seconds == rules.scarab.seconds > 30


async def test_back_goes_up_one_level_instead_of_undoing_the_last_click(db):
    nav, inter = await hub("home")
    await nav.show(inter, "map")
    await nav.show(inter, "fish")
    await nav.show(inter, "radar")
    await nav.show(inter, "fish")  # (the radar's own way back to the fishing page)
    assert nav.stack == ["home", "map", "fish"]  # the radar is not left behind as a place to "go back" to
    await nav.back(inter)
    assert nav.screen.id == "map"
    await nav.back(inter)
    assert nav.screen.id == "home"


def test_only_tools_cannot_be_sold():
    reg = get_registry()
    assert [i.id for i in reg.items.values() if not i.is_instance and not i.sellable] == []
    assert all(not i.sellable for i in reg.items.values() if i.is_instance)


def _nav_labels(nav):
    return {b.label for b in buttons(nav)}


async def test_a_private_tree_hides_home_and_back_but_a_plain_page_shows_them(db):
    nav, inter = await hub("forage")
    assert {"Home", "Back"} <= _nav_labels(nav)  # no leave button here, so the controller is shown
    await with_axe()
    await click(nav, inter, "Chop a tree")
    assert nav.screen.tab == "own" and nav.screen.locked and "Leave" in _nav_labels(nav) and not {"Home", "Back"} & _nav_labels(nav)
    await click(nav, inter, "Leave")
    assert nav.screen.id == "forage" and {"Home", "Back"} <= _nav_labels(nav)


@pytest.mark.parametrize("screen_id", ["grove", "party"])
async def test_shared_tree_pages_hide_home_and_back(db, screen_id):
    nav, inter = await hub("trees", tab=screen_id)
    assert nav.screen.locked and not {"Home", "Back"} & _nav_labels(nav)
    await nav.screen.on_abandon()  # nothing half-done to settle: must not raise


async def test_a_line_in_the_water_hides_home_and_back_and_a_timeout_cancels_it(db, monkeypatch):
    from cococap.services import fishing, party_boss

    nav, inter = await hub("fish")
    assert {"Home", "Back"} <= _nav_labels(nav)  # no line out: the controller is shown
    screen = nav.screen
    reported = []
    monkeypatch.setattr(party_boss, "report", AsyncMock(side_effect=lambda *a: reported.append(a)))
    screen.cast = SimpleNamespace(party_fight=3, status=lambda t: "waiting")
    assert screen.locked and screen.hides_nav
    await screen.on_abandon()
    assert screen.cast is None and reported and reported[0][1] == "failed" and not screen.locked
    await screen.on_abandon()  # a second time does nothing
    assert len(reported) == 1


async def test_home_shows_pending_party_and_trade_invites(db):
    import time

    from cococap.services import party_invites, trade

    nav, _ = await hub("home", user_id=61)
    assert "Party invite" not in all_text(nav) and "Trade invite" not in all_text(nav)
    party_invites._pending[61] = party_invites.Invite(1, 62, 61, time.time() + 60)
    trade._invites[61] = trade.Invite(63, 61, time.time() + 60)
    try:
        nav, inter = await hub("home", user_id=61)
        assert "Party invite" in all_text(nav) and "Trade invite" in all_text(nav)
        accept = find_button(nav, "Accept")
        await accept.callback(inter)
        assert nav.screen.id == "party"
        nav, inter = await hub("home", user_id=61)
        await find_button(nav, "Open").callback(inter)
        assert nav.screen.id == "trade"
    finally:
        party_invites.clear()
        trade._invites.clear()


async def test_rare_drops_are_on_the_one_loot_screen_with_again_and_the_odds(db):
    from cococap.services import odds
    from cococap.ui.rewards import rewards_result

    nav, inter = await hub("forage")
    again = AsyncMock()
    screen = nav.screen
    screen.result = rewards_result("TIMBER!", items={"material_copper_ore": 2, "material_iron_wedge": 1, "scroll_double_strike": 1}, xp=40, odds=odds.foraging(),
                                   again=again, again_label="Another tree", back_label="Back to foraging")
    inter.followup.send.reset_mock()
    await screen.refresh(inter)
    assert nav.screen.id == "result" and "Copper Ore" in all_text(nav) and "Double Strike" in all_text(nav) and "Wedge" in all_text(nav)
    assert {b.label for b in buttons(nav)} >= {"Another tree", "Back to foraging"} and not find_button(nav, "Another tree").disabled
    burl_odds = next(g.scroll.odds for g in get_registry().foraging.chopping.grains if g.id == "burl")  # Double Strike: Burl grain only
    assert inter.followup.send.await_count == 0 and "Super rare find" in all_text(nav) and f"1 in {burl_odds:,} trees felled" in all_text(nav)
    assert find_button(nav, "Share") is not None  # no popup any more: the rare find, its odds and a Share button are on the loot screen
    await click(nav, inter, "Back to foraging")
    assert nav.screen.id == "forage"


async def test_the_mine_page_shows_the_kind_of_mine_and_mine_again_rolls_a_new_one(db, monkeypatch):
    rules = get_registry().mining
    kinds = iter([rules.mine_type("gold_vein"), rules.mine_type("standard")])
    monkeypatch.setattr(mine_service, "roll_mine_type", lambda _rules, _rng: next(kinds))
    nav, inter = await enter_mines()
    gold = rules.mine_type("gold_vein")
    assert nav.screen.run.mine_type is gold
    assert gold.name in all_text(nav) and gold.description in all_text(nav)
    await click(nav, inter, "Leave & bank")
    await continue_through(nav, inter)
    await click(nav, inter, "Mine again")
    standard = rules.mine_type("standard")
    assert nav.screen.run.mine_type is standard and standard.name in all_text(nav) and gold.name not in all_text(nav)


async def test_the_mining_page_mentions_that_mines_come_in_kinds(db):
    nav, _ = await hub("mining")
    assert "Gold Vein" in all_text(nav)


async def test_the_community_tree_lists_only_the_top_three_choppers(db, monkeypatch):
    freeze_time(monkeypatch)
    users = [await with_axe(i) for i in range(1, 6)]
    for i, user in enumerate(users):  # player 1 chops least, player 5 most
        await foraging_service.chop_community(user, 10 * (i + 1), OPEN_HOUR)
    nav, _ = await hub("trees", tab="grove", user_id=1)
    text_ = all_text(nav)
    assert "**5** chopper" in text_ and text_.count("🥇") == 1 and text_.count("🥈") == 1 and text_.count("🥉") == 1
    assert "**50** hp" in text_ and "**40** hp" in text_ and "**30** hp" in text_
    assert "**20** hp" not in text_.split("You:")[0]  # (4th and 5th place are not listed)
    tree = await foraging_service.community_tree(users[0], OPEN_HOUR)
    assert [uid for uid, _ in tree.top] == [5, 4, 3]


async def test_wiki_item_page_has_a_big_thumbnail_when_the_emoji_is_uploaded(db):
    from types import SimpleNamespace

    from cococap import emojis

    emojis.load([SimpleNamespace(name="fish_cod", id=7, animated=False, __str__=lambda s: "<:cod:7>")])
    try:
        nav, inter = await hub("wiki", topic="items", skill="fishing", item="fish_cod")
        assert any(isinstance(c, ui.Thumbnail) for c in nav.walk_children())
    finally:
        emojis.load([])


@pytest.mark.world
async def test_the_map_shows_the_travelling_merchant_where_it_stands_today(db):
    from cococap.services import areas, community, market

    reg = get_registry()
    user = await User.get(1)
    await go_to_area(user, len(reg.areas.areas) - 1)  # reached everywhere
    where = await market.area_of(user, "merchant", reg)
    await community.update(areas._key(user.id), areas._DEFAULT, lambda d: d.update(current=where))
    nav, inter = await hub("map", tab="shops")
    await open_row(nav, inter, "Travelling Merchant")
    while nav.screen.id == "dialogue":  # the merchant greets you first (ui/dialogue.py)
        await click(nav, inter, "Continue")
    assert nav.screen.id == "shop" and "Restocks in" in all_text(nav)
    away = 0 if where else 1
    await community.update(areas._key(user.id), areas._DEFAULT, lambda d: d.update(current=away))
    nav, _ = await hub("map", tab="shops")
    assert f"is in {reg.areas.areas[where].emoji} {reg.areas.areas[where].name} today" in all_text(nav)


@pytest.mark.world
async def test_the_area_merchant_greets_you_on_the_map_once_the_shop_is_open(db):
    reg = get_registry()
    user = await User.get(1)
    index = reg.areas.area_index(reg.areas.gate("shop").area)
    await go_to_area(user, index)
    nav, _ = await hub("map", tab="shops")
    assert reg.areas.areas[index].merchant_line[:25] in all_text(nav)
