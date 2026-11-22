from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class ItemInstance:
    """A unique object owned by a player. Use cococap.services.equipment for its effective stats."""

    id: int
    owner_id: int
    template_id: str
    rolled: dict[str, float | int | str] = field(default_factory=dict)
    enchants: dict[str, int] = field(default_factory=dict)
    traits: list[str] = field(default_factory=list)
    smith_id: int | None = None  # set only for tools a player smithed
    parts: dict | None = None  # smithed tools: {"base": {"tier", "trait"}, "trim": ..., "accent": ...}
    quality: str | None = None
    cosmetic: dict = field(default_factory=dict)
    created_at: datetime | None = None  # when it was made (a smithed tool: its craft date)
