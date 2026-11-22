"""Level-ups. After every click the navigator compares levels (`snapshot`) and, when one went up, pays its rewards (`rewards`,
services/levels.py) and shows the Level up! screen (`nav.LevelUpScreen`, lines from `reward_lines`), so no skill screen has to know."""



from cococap import emojis
from cococap.registry import get_registry
from cococap.services import pets
from cococap.ui.components import xp_bar
from cococap.user import User


SKILLS = tuple(emojis.SKILL_ICONS)


PET = "pet:"  # the key of the active pet in a snapshot (so a pet level-up rides in the same notice)


async def snapshot(user: User) -> dict[str, int]:
    """Every skill's level right now, plus the active pet's (key `pet:<id>`)."""
    levels = {name: User.xp_to_level((await user.skill(name)).xp) for name in SKILLS}
    house = user.pethouse
    if house.active in house.pets:
        reg = get_registry()
        levels[PET + house.active] = pets.pet_level(house.pets[house.active].xp, reg.pets[house.active].rarity, reg)
    return levels


def message(skill: str, old: int, new: int, xp: int) -> str:
    """The text for one skill (separate from sending it so it can be tested). A jump over several levels is ONE line: `level up! 1 -> 5`."""
    overflow, needed = User.xp_for_next_level(xp)
    fraction = overflow / needed if needed else 0
    return (  # one line: icon, name, old -> new, a short bar and what is left
        f"{emojis.ui('star', '🎉')} {emojis.skill(skill)} **{skill.title()}** level up! **{old} -> {new}**  "
        f"{xp_bar(fraction, 6)} {overflow:,}/{needed:,} xp to level {new + 1}"
    )


def pet_message(pet_id: str, old: int, new: int, xp: int, registry=None) -> str:
    """The same one-line notice for the active pet (it rides in the player's own level-up popup)."""
    reg = registry or get_registry()
    pet = reg.pets[pet_id]
    top = new >= reg.economy.pets.max_level
    low, high = pets.level_xp(new, pet.rarity, reg), pets.level_xp(new + 1, pet.rarity, reg)
    fraction = 1.0 if top or high <= low else (xp - low) / (high - low)
    tail = "max level" if top else f"{xp - low:,}/{high - low:,} xp to level {new + 1}"
    return f"{emojis.icon('pet', '🐾')} {pet.emoji} **{pet.name}** level up! **{old} -> {new}**  {xp_bar(fraction, 6)} {tail}"


# The skill a screen belongs to (for the "you and your pet" progress line on its result screens).
SCREEN_SKILL = {"mining": "mining", "mine": "mining", "reactor": "mining", "fish": "fishing", "fishlog": "fishing", "fishpots": "fishing",
                "forage": "foraging", "trees": "foraging", "farm": "farming", "fight": "combat", "combat": "combat"}


async def tag_pet_xp(user: User, screen_id: str, lines: list[str]) -> list[str]:
    """Put the pet's xp bonus next to the xp in the totals line: `**+120** xp (🐕 +5%)`. Nothing changes without a bonus."""
    skill = SCREEN_SKILL.get(screen_id)
    house = user.pethouse
    if skill is None or house.active not in house.pets:
        return lines
    bonus = await pets.xp_bonus(user, skill)
    if bonus <= 0:
        return lines
    tag = f" xp ({get_registry().pets[house.active].emoji} +{bonus:.0%})"
    return [line.replace("** xp", "**" + tag, 1) if "** xp" in line else line for line in lines]


async def progress_line(user: User, screen_id: str) -> str | None:
    """One compact line on a result screen: your level and bar in the skill you were playing, and your active pet's level and bar."""
    skill = SCREEN_SKILL.get(screen_id)
    if skill is None:
        return None
    xp = (await user.skill(skill)).xp
    overflow, needed = User.xp_for_next_level(xp)
    parts = [f"{emojis.skill(skill)} Lv {User.xp_to_level(xp)} {xp_bar(overflow / needed if needed else 0, 6)} {overflow:,}/{needed:,}"]
    house, reg = user.pethouse, get_registry()
    if house.active in house.pets:
        pet, owned = reg.pets[house.active], house.pets[house.active]
        level = pets.pet_level(owned.xp, pet.rarity, reg)
        low, high = pets.level_xp(level, pet.rarity, reg), pets.level_xp(level + 1, pet.rarity, reg)
        top = level >= reg.economy.pets.max_level or high <= low
        parts.append(f"{pet.emoji} Lv {level} {xp_bar(1.0 if top else (owned.xp - low) / (high - low), 6)}" + ("" if top else f" {owned.xp - low:,}/{high - low:,}"))
    return "-# " + "   ".join(parts)


# ---- the level-up screen (docs/plans/levelup-rewards.md) ---------------------------------------------------------------------------------
def _stat_name(stat: str) -> str:
    return stat.removesuffix("_pct").replace("_", " ")


async def rewards(user: User, seen: dict[str, int] | None):
    """Pay the rewards of every skill that went up since `seen` (services/levels.grant: once per level) and return
    (rewards, pet lines, the levels to remember). Nothing when this is the first look."""
    from cococap.services import levels

    now = await snapshot(user)
    if seen is None:
        return [], [], now
    out, pet_lines = [], []
    for name, level in now.items():
        old = seen.get(name, level)
        if level <= old:
            continue
        if name.startswith(PET):
            pet_lines.append(pet_message(name[len(PET):], old, level, user.pethouse.pets[name[len(PET):]].xp))
        else:
            out.append(await levels.grant(user, name, old, level))
    return out, pet_lines, now


async def reward_lines(user: User, reward) -> list[str]:
    """One skill's block on the level-up screen: the level, bits, stats, items and parts, mastery points and what opened."""
    from cococap.services import smithing

    reg = get_registry()
    lines = [message(reward.skill, reward.old, reward.new, (await user.skill(reward.skill)).xp)]
    if reward.bits:
        lines.append(f"{emojis.currency('bits')} **+{reward.bits:,}** bits")
    for stat, amount in reward.stats.items():
        lines.append(f"{emojis.icon('milestone', '📈')} **+{amount:.1%}** {_stat_name(stat)} (now +{reward.totals.get(stat, amount):.1%})")
    for item_id, qty in reward.items.items():
        item = reg.item(item_id)
        lines.append(f"{emojis.icon('gift', '🎁')} **{qty}x** {item.display}")
    lines += [smithing.part_line(part, reg) for part in reward.parts]
    if reward.mastery_points:
        lines.append(f"{emojis.icon('star', '🌟')} **+{reward.mastery_points}** mastery point{'s' if reward.mastery_points > 1 else ''} to spend")
    lines += [f"{emojis.icon('sparkle', '✨')} **New!** {what}" for what in reward.unlocks]
    return lines
