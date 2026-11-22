"""Character dialogue (ui/dialogue.py): one line per Continue, the portrait beside it, then the character's own screen."""

import pytest

from cococap.registry import get_registry
from cococap.services import market
from tests.test_hub import all_text, click, hub


@pytest.mark.asyncio
async def test_merchant_talks_line_by_line_then_opens_its_tab(db):
    lines = market.config("merchant", get_registry()).dialogue
    assert lines, "the merchant has dialogue in configs/market.toml"
    nav, inter = await hub("map")
    await nav.screen._greeter("merchant")(inter)  # the merchant's Open button on the Map
    for line in lines:
        assert nav.screen.id == "dialogue" and line in "\n".join(
            t.content for s in nav.walk_children() for t in getattr(s, "children", []) if hasattr(t, "content"))
        assert any(name == "portrait.png" for name, _ in nav._files)
        await click(nav, inter, "Continue")
    assert nav.screen.id == "shop" and "Restocks in" in all_text(nav)  # the merchant's tab, not the Buy tab
