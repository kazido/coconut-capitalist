import asyncio

import pytest

from cococap.db import queries
from cococap.user import User
from tests.conftest import set_columns


async def test_leaderboards(db):
    for uid, purse in [(1, 100), (2, 550), (3, 20), (99, 10_000)]:
        await set_columns(await User.get(uid), purse=purse, name=f"p{uid}")
    await (await User.get(1)).inc_stat("drops_claimed", 4)
    await (await User.get(3)).inc_stat("drops_claimed", 9)
    await (await User.get(2)).add_xp("mining", 300)

    bits = await queries.leaderboard("bits", exclude=99)  # 99 is the "house"
    assert [(e.rank, e.discord_id, e.value) for e in bits] == [(1, 2, 550), (2, 1, 100), (3, 3, 20)]
    drops = await queries.leaderboard("stat:drops_claimed")
    assert [(e.discord_id, e.value) for e in drops] == [(3, 9), (1, 4)]
    assert [e.discord_id for e in await queries.leaderboard("skill:mining")] == [2]
    assert [e.discord_id for e in await queries.leaderboard("bits", limit=1, exclude=99)] == [2]

    me = await queries.position_of("bits", 3, exclude=99)
    assert (me.rank, me.value) == (3, 20)
    assert await queries.position_of("skill:farming", 1) is None  # no score yet
    assert await queries.bits_in_circulation(exclude=99) == 670


async def test_megadrop_row(db):
    await queries.ensure_megadrop("01-01-2026")
    await queries.ensure_megadrop("12-31-2099")  # second call must not reset anything
    await asyncio.gather(*(queries.update_megadrop(inc={"amount": 100, "counter": 1}) for _ in range(5)))
    await queries.update_megadrop(last_winner=42)
    row = await queries.get_megadrop()
    assert (row.amount, row.counter, row.last_winner, row.date_started) == (500, 5, 42, "01-01-2026")


async def test_unknown_leaderboard_category_is_an_error(db):
    with pytest.raises(KeyError):
        await queries.leaderboard("nonsense")


# ---- the party xp bonus (applies to every skill) --------------------------------------------------------------------


