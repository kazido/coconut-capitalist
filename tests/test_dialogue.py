"""Character dialogue (ui/dialogue.py): one line per Continue, the portrait beside it, then the character's own screen."""

import pytest

from cococap.registry import get_registry
from cococap.services import market
from tests.test_hub import all_text, click, hub


@pytest.mark.asyncio
async def test_merchant_talks_line_by_line_then_opens_its_tab(db):
    lines = market.config("merchant", get_registry()).dialogue
    assert lines, "the merchant has dialogue in configs/market.toml"
    nav, inter = await hub("map", tab="shops")
    await nav.screen.pane._greeter("merchant")(inter)  # the merchant's Open button on the Map
    for line in lines:
        assert nav.screen.id == "dialogue" and line in "\n".join(
            t.content for s in nav.walk_children() for t in getattr(s, "children", []) if hasattr(t, "content"))
        assert any(name == "portrait.png" for name, _ in nav._files)
        await click(nav, inter, "Continue")
    assert nav.screen.id == "shop" and "Restocks in" in all_text(nav)  # the merchant's tab, not the Buy tab


@pytest.mark.asyncio
async def test_a_once_only_dialogue_plays_the_first_time_only(db):
    from cococap.ui.dialogue import DialogueScreen, talk

    nav, inter = await hub("map")
    opened = []

    async def then(interaction):
        opened.append(True)

    async def meet():
        await talk(nav.screen, inter, DialogueScreen(nav, "Stranger", "stranger", ["Hello."], then, once="stranger:0"))

    await meet()
    assert nav.screen.id == "dialogue" and not opened
    await click(nav, inter, "Continue")
    assert opened == [True]
    await meet()  # second time: straight through, no dialogue page
    assert opened == [True, True]
    nav2, inter2 = await hub("map", user_id=2)  # seen is per player
    await talk(nav2.screen, inter2, DialogueScreen(nav2, "Stranger", "stranger", ["Hello."], then, once="stranger:0"))
    assert nav2.screen.id == "dialogue"


def test_every_character_who_talks_has_a_portrait():
    """Every quest speaker, the companion, both rotating shops and the imbuers have a real headshot in cococap/assets/portraits
    (art/gen/portraits.py draws them from art/portraits.toml); a new character without one would show the placeholder."""
    from cococap.screens.map import QuestsPane
    from cococap.services import forge
    from cococap.ui import dialogue

    reg = get_registry()
    ids = {QuestsPane._speaker(q, reg)[1] for q in reg.quests.quests if q.speaker}
    ids |= {reg.quests.companion.portrait, *market.SHOPS, *(who.id for who in forge.config(reg).imbuers)}
    missing = sorted(i for i in ids if not (dialogue._PORTRAITS / f"{i}.png").exists())
    assert not missing, f"no portrait for {missing}: add them to art/portraits.toml and run python art/gen/portraits.py"
