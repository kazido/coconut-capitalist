"""A little fanfare when something rare drops, so a good find does not scroll by unnoticed.

Two levels, worked out from the item itself (its rarity and how rare its drop is), so new items need no extra data:

* **rare** (level 1): rarity 4+ and a drop odds of 1 in 100 or worse -- a scroll, a good wedge, a gem. A short highlighted line.
* **super rare** (level 2): rarity 5+ (or 1 in 700 or worse) -- Spirits, gemstones, aged feathers. A big banner.

Plain finds (ores you dig all day, fish -- which have their own colours -- and crops) never get one.
"""

from collections.abc import Mapping

from cococap import emojis
from cococap.registry import Item, get_registry

RARE_ODDS, SUPER_ODDS = 100, 700  # a drop's 1-in-N
NO_FLAIR = {"fish", "crop"}


def level(item: Item) -> int:
    """0 = nothing special, 1 = a rare find, 2 = a super rare find."""
    if item.category in NO_FLAIR or item.rarity < 4:
        return 0
    if item.category == "scroll":  # scrolls are rare by design (see scrolls.toml): always a big moment
        return 2
    odds = item.drop.rate if item.drop else None
    if odds is not None and odds < RARE_ODDS:  # something that drops all the time is not a surprise
        return 0
    if item.rarity >= 5 or (odds is not None and odds >= SUPER_ODDS):
        return 2
    return 1


def finds(drops: Mapping[str, int]) -> list[tuple[int, Item, int]]:
    """The rare finds in `drops` (item id -> quantity) as (level, item, quantity), the best first."""
    reg = get_registry()
    found = [(level(reg.item(i)), reg.item(i), q) for i, q in drops.items() if q > 0]
    found = [f for f in found if f[0]]
    found.sort(key=lambda f: (-f[0], -f[1].rarity))
    return found


def announce(lvl: int, item: Item, quantity: int) -> str:
    """The fanfare for one find: a big banner (level 2) or a short highlighted line (level 1)."""
    what = f"{quantity:,} {item.display}"
    if lvl == 2:
        head = f"## {emojis.icon('star', '🌟')}{emojis.icon('sparkle', '✨')} SUPER RARE DROP! {emojis.icon('sparkle', '✨')}{emojis.icon('star', '🌟')}\n### {what}"
        return f"{head}\n*{item.description}*" if item.description else head
    return f"{emojis.icon('sparkle', '✨')} **Rare drop!** {what}"


def named_banner(part_name: str, weapon_name: str) -> str:
    """The big banner for a named weapon part (configs/named_weapons.toml): always a super rare find (level 2)."""
    star, sparkle = emojis.icon("star", "🌟"), emojis.icon("sparkle", "✨")
    return f"## {star}{sparkle} NAMED PART! {sparkle}{star}\n### {part_name}\n*Forge it with a matching part to make the {weapon_name}.*"


def banner(drops: Mapping[str, int]) -> str:
    """The announcement for the best find in `drops` (item id -> quantity), or "" when there is none."""
    return "\n".join(announce(*f) for f in finds(drops))
