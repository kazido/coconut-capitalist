from tests.test_hub import all_text, find_button, hub


async def test_the_map_no_longer_lists_the_forge(db):
    nav, _ = await hub("map")
    assert "Smithing" not in all_text(nav)


async def test_the_inventory_smithing_button_opens_the_smithing_page(db):
    nav, inter = await hub("inventory")
    await find_button(nav, "Smithing").callback(inter)
    assert nav.screen.id == "smithing"
