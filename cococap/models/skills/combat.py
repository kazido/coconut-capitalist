from pydantic import BaseModel, Field
from .base import Skill


class Stats(BaseModel):
    monsters_slain: int = 0
    bosses_slain: int = 0


class Combat(Skill):
    stats: Stats = Field(default_factory=Stats)
    class_xp: dict[str, int] = Field(default_factory=dict)  # class id ("unarmed" for bare hands) -> xp earned fighting as it; same curve as skill xp
    loadout: dict[str, list[str]] = Field(default_factory=dict)  # weapon kind (older saves: class id) -> the skill ids on your fight buttons (empty = first unlocked)
    kills: dict[str, int] = Field(default_factory=dict)  # enemy id -> how many you have slain (the Bestiary)
