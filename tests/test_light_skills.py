from tests.test_hub import all_text, hub, open_row


async def test_the_map_no_longer_lists_the_forge(db):
    nav, _ = await hub("map")
    assert "Smithing" not in all_text(nav)


async def test_the_home_crafting_row_opens_the_crafting_page(db):
    nav, inter = await hub("home")
    assert "Crafting" in all_text(nav)
    await open_row(nav, inter, "Crafting")
    assert nav.screen.id == "smithing"
