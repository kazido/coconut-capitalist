from tests.test_hub import all_text, hub, open_row


async def test_the_map_lists_the_forge_with_the_smithing_level(db):
    nav, _ = await hub("map")
    text = all_text(nav)
    assert "Smithing" in text and "Lv 1" in text


async def test_the_smithing_row_opens_the_smithing_page(db):
    nav, inter = await hub("map")
    await open_row(nav, inter, "Smithing")
    assert nav.screen.id == "smithing"
