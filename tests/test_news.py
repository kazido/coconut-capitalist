"""Player news: notices pop up once per player; the News page (Messages, Changelog) renders and pages."""

from datetime import date

import pytest

from cococap.registry import get_registry
from cococap.registry.models import ChangelogEntry, Notice
from cococap.services import news
from cococap.user import User


def notice(i: int, body: str = "Something changed.") -> Notice:
    return Notice(id=f"n{i}", date=date(2026, 1, i), title=f"Notice {i}", body=body)


@pytest.fixture
def two_notices(monkeypatch):
    reg = get_registry()
    monkeypatch.setattr(reg, "notices", [notice(2), notice(1)])
    return reg.notices


def test_shipped_news_files_load():
    reg = get_registry()
    assert reg.notices and reg.changelog
    assert [n.date for n in reg.notices] == sorted((n.date for n in reg.notices), reverse=True)
    assert [e.date for e in reg.changelog] == sorted((e.date for e in reg.changelog), reverse=True)


def test_pages_pack_blocks_in_order_under_the_budget():
    blocks = ["a" * 700, "b" * 700, "c" * 700, "d" * 3000]
    pages = news.pages(blocks, per_page=1500)
    assert pages == [["a" * 700, "b" * 700], ["c" * 700], ["d" * 3000]]
    assert news.pages([]) == [[]]


