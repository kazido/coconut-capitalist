"""Settings and fixed game constants. Secrets and local settings come from the environment (.env in the project root)."""

import os
from enum import Enum
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir)))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

# The SQLite save (relative paths are resolved against the project root). `./play` sets data/dev.db.
DATABASE_PATH = os.path.join(PROJECT_ROOT, os.getenv("DATABASE_PATH", "data/cococap.db"))
FILE_LOGGING = os.getenv("FILE_LOGGING", "0") == "1"  # also log to logs/server.log


# The tools every player gets for free (the shop sells none): one per skill, claimed on the first /play or from the Tools page.
STARTER_TOOLS = ("tool_pickaxe_rookie", "tool_axe_starter", "tool_rod_starter", "tool_can_tin")

# Weapons are smithed, never given at signup (so not in STARTER_TOOLS).
# The 12 weapon types (plan: docs/plans/weapon-types.md), by class. The melee axe is `battleaxe` because the foraging tool kind `axe` exists.
WEAPON_KINDS_BY_CLASS = {
    "melee": ("sword", "battleaxe", "daggers"),
    "archer": ("bow", "crossbow", "sling"),
    "wizard": ("staff", "wand", "orb"),
    "tank": ("shield", "mace", "gauntlets"),
}
WEAPON_KINDS = tuple(k for kinds in WEAPON_KINDS_BY_CLASS.values() for k in kinds)
WEAPON_TEMPLATES = tuple(f"tool_{k}_starter" for k in WEAPON_KINDS)


class Rarities(Enum):
    COMMON = (1, "Common", "0x8E9AAF")
    UNCOMMON = (2, "Uncommon", "0x4FCB6B")
    RARE = (3, "Rare", "0x3D8BFF")
    SUPER_RARE = (4, "Super Rare", "0xBA36F7")
    LEGENDARY = (5, "Legendary", "0xFFB020")
    MYTHICAL = (6, "Mythical", "0xFF4FD8")
    PREMIUM = (7, "Premium", "0xFF4D4D")
    CELESTIAL = (8, "Celestial", "0xFFF3A0")  # reserved for later; its art border is a gold -> cyan gradient (art/palette.toml color2)

    def __new__(cls, value, name, color):
        obj = object.__new__(cls)
        obj._value_ = value
        obj.rarity_name = name
        obj.color = color
        return obj

    @classmethod
    def from_value(cls, value: int):
        return cls(value)


# Quest items have no rarity: their own label and colour (a teal nothing else uses).
QUEST_ITEM_LABEL = "Quest Item"
QUEST_ITEM_COLOUR = 0x1ABC9C
