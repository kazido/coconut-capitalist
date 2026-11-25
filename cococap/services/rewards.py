"""The one-way bits -> luckbucks exchange (capped per day)."""

from cococap.errors import GameRuleError
from cococap.registry import Registry, get_registry
from cococap.user import InsufficientFunds, User


class ExchangeError(GameRuleError):
    pass


async def exchange_bits(user: User, luckbucks: int, registry: Registry | None = None) -> tuple[int, int]:
    """Buy `luckbucks` with bits. Returns (luckbucks received, bits spent).

    Limited per day; if the limit trims the order, the unused bits are returned.
    """
    rules = (registry or get_registry()).economy.exchange
    if luckbucks < 1:
        raise ExchangeError("Exchange at least 1 luckbuck.")
    cost = luckbucks * rules.bits_per_luckbuck
    try:
        await user.spend("purse", cost)
    except InsufficientFunds:
        raise ExchangeError(f"You need {cost:,} bits for that.") from None
    try:
        granted = await user.grant_daily_capped("exchange", "luckbucks", luckbucks, rules.daily_limit)
    except Exception:
        await user.credit("purse", cost)
        raise
    if granted < luckbucks:
        await user.credit("purse", (luckbucks - granted) * rules.bits_per_luckbuck)
    if granted == 0:
        raise ExchangeError(f"You've reached today's exchange limit of {rules.daily_limit:,} luckbucks.")
    return granted, granted * rules.bits_per_luckbuck
