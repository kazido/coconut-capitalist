import pytest

from cococap.registry import get_registry
from cococap.services import rewards
from cococap.services.rewards import ExchangeError, exchange_bits
from cococap.user import User
from tests.conftest import set_columns

RULES = get_registry().economy


async def test_new_players_start_with_luckbucks(db):
    assert (await User.get(1)).luckbucks == RULES.starting_luckbucks


async def test_exchange_converts_bits_one_way_at_the_posted_rate(db):
    user = await User.get(1)
    await set_columns(user, purse=100_000)
    got, spent = await exchange_bits(user, 10)
    assert (got, spent) == (10, 10 * RULES.exchange.bits_per_luckbuck)
    assert user.luckbucks == 110 and user.purse == 100_000 - spent


async def test_exchange_validation_and_daily_limit_refund(db):
    user = await User.get(1)
    await set_columns(user, purse=10**9)
    with pytest.raises(ExchangeError):
        await exchange_bits(user, 0)
    poor = await User.get(2)
    with pytest.raises(ExchangeError, match="need"):
        await exchange_bits(poor, 1)
    limit = RULES.exchange.daily_limit
    got, _ = await exchange_bits(user, limit - 1)
    got2, spent2 = await exchange_bits(user, 10)  # only 1 fits today
    assert (got2, spent2) == (1, RULES.exchange.bits_per_luckbuck)
    bits_after = user.purse
    with pytest.raises(ExchangeError, match="limit"):
        await exchange_bits(user, 5)
    assert (await User.get(1)).purse == bits_after  # a refused exchange costs nothing
