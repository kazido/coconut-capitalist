"""What the app is sent about items (cococap/api/views.py)."""

from cococap.api.views import item_view
from cococap.registry import get_registry

REG = get_registry()


def test_a_starred_item_is_named_like_its_base_and_carries_its_stars():
    starred = next(i for i in REG.items.values() if i.star_of)
    view = item_view(starred)
    assert view["name"] == REG.item(starred.star_of).name and view["stars"] == starred.stars > 0
    assert starred.name != view["name"]  # (the registry keeps the marks for server text)
