"""Quests (configs/quests.toml): a story through the seven areas plus side quests, all read from counters the game already keeps.

Rules, no discord. A quest is `locked` (its area is not reached yet, or an earlier story quest of its area is unclaimed), `active`,
`ready` (goal met, waiting for Claim) or `claimed`. Goals of kind stat / skill_stat / kills count from the moment the quest becomes
active (a baseline is stored then, so a veteran's lifetime total does not finish it at once); the others compare your current value.

State is one small JSON document per player in services.community, `quests:<uid>` (atomic, no migration):
`{"active": {quest_id: baseline}, "claimed": [quest_id, ...]}`. Nothing here is forced: the story is optional but well rewarded.
"""

import random
from collections import Counter
from dataclasses import dataclass

from cococap.errors import GameRuleError
from cococap.registry import Registry, get_registry
from cococap.registry.models import QUEST_COUNTED_FROM_START, Quest, QuestGoal
from cococap.services import areas, community, named_weapons, smithing
from cococap.user import SKILL_MODELS, User

_DEFAULT = {"active": {}, "claimed": []}

LOCKED, ACTIVE, READY, CLAIMED = "locked", "active", "ready", "claimed"


def _key(user_id: int) -> str:
    return f"quests:{user_id}"


def rules(registry: Registry | None = None):
    reg = registry or get_registry()
    if reg.quests is None:
        raise RuntimeError("configs/quests.toml is missing")
    return reg.quests


@dataclass
class QuestStatus:
    quest: Quest
    state: str
    progress: int = 0  # how far along (0..target)
    target: int = 1
    reward_bits: int = 0
    unlocked_by: str | None = None  # a locked quest: what opens it ("Reach <area>" / "Finish <title>")
    part_line: str = ""  # a claim that paid a part: its one-line description

    @property
    def done(self) -> bool:
        return self.progress >= self.target


async def current_value(user: User, goal: QuestGoal, registry: Registry | None = None) -> int:
    """What the goal's counter reads right now (before taking away the baseline)."""
    reg = registry or get_registry()
    kind = goal.kind
    if kind in ("stat", "best"):
        return await user.get_stat(goal.key)
    if kind == "skill_stat":
        return int(getattr((await user.skill(goal.skill)).stats, goal.field, 0))
    if kind == "kills":
        return int((await user.skill("combat")).kills.get(goal.enemy, 0))
    if kind == "level":
        return User.xp_to_level((await user.skill(goal.skill)).xp)
    if kind == "ship_tier":
        return (await areas.state(user, reg)).tier
    if kind == "mastery_nodes":
        return sum(len((await user.skill(name)).mastery) for name in SKILL_MODELS)
    if kind == "pets_owned":
        await user.refresh()
        return len(user.pethouse.pets)
    if kind == "held":
        return await user.item_quantity(goal.item)
    raise ValueError(kind)


def reward_bits(quest: Quest, registry: Registry | None = None) -> int:
    reg = registry or get_registry()
    index = reg.areas.area_index(quest.area)
    area_rules = rules(reg)
    # minutes of play the goal takes x what an active minute pays in that area x the share a quest pays there
    return round(quest.minutes * area_rules.bits_per_minute[index] * area_rules.rate[index])


def _available(quest: Quest, data: dict, highest: int, reg: Registry) -> tuple[bool, str | None]:
    """May this quest be active now? (area reached, and for a story quest the one before it in its area is claimed)."""
    area = reg.areas.areas[reg.areas.area_index(quest.area)]
    if reg.areas.area_index(quest.area) > highest:
        return False, f"Reach {area.name}"
    if quest.after and quest.after not in data["claimed"]:
        return False, f"Finish {rules(reg).quest(quest.after).title}"
    if quest.chain == "story":
        chain = [q for q in rules(reg).quests if q.area == quest.area and q.chain == "story"]
        at = chain.index(quest)
        if at and chain[at - 1].id not in data["claimed"]:
            return False, f"Finish {chain[at - 1].title}"
    return True, None


async def refresh(user: User, registry: Registry | None = None) -> None:
    """Activate every newly available quest, storing the baseline of the counters that count from the start."""
    reg = registry or get_registry()
    highest = (await areas.state(user, reg)).highest
    data = await community.read(_key(user.id), _DEFAULT)
    fresh = {}
    for q in rules(reg).quests:
        if q.id in data["claimed"] or q.id in data["active"]:
            continue
        if not _available(q, data, highest, reg)[0]:
            continue
        fresh[q.id] = await current_value(user, q.goal, reg) if q.goal.kind in QUEST_COUNTED_FROM_START else 0
    if not fresh:
        return

    def activate(doc: dict) -> None:
        for quest_id, baseline in fresh.items():
            doc["active"].setdefault(quest_id, baseline)  # (setdefault: two refreshes at once never move a baseline)

    await community.update(_key(user.id), _DEFAULT, activate)


async def status(user: User, area: str | None = None, registry: Registry | None = None) -> list[QuestStatus]:
    """Every quest (of one area, or all), in file order, with its state and progress."""
    reg = registry or get_registry()
    await refresh(user, reg)
    data = await community.read(_key(user.id), _DEFAULT)
    highest = (await areas.state(user, reg)).highest
    out = []
    for q in rules(reg).quests:
        if area is not None and q.area != area:
            continue
        target = q.goal.target
        if q.id in data["claimed"]:
            out.append(QuestStatus(q, CLAIMED, target, target, reward_bits(q, reg)))
            continue
        ok, why = _available(q, data, highest, reg)
        if not ok or q.id not in data["active"]:
            out.append(QuestStatus(q, LOCKED, 0, target, reward_bits(q, reg), why))
            continue
        value = await current_value(user, q.goal, reg) - int(data["active"][q.id])
        progress = min(max(value, 0), target)
        out.append(QuestStatus(q, READY if progress >= target else ACTIVE, progress, target, reward_bits(q, reg)))
    return out


async def roll_finds(user: User, skill: str, rng: random.Random | None = None, registry: Registry | None = None) -> Counter:
    """The quest items one action of `skill` turns up: for each ACTIVE quest of the area you are in that wants this skill's find and whose item you
    do not hold yet, one roll at the quest's chance. Each item can be found only while its quest is open, so it is only ever got once."""
    reg = registry or get_registry()
    wanted = [q for q in rules(reg).quests if q.find is not None and q.find.skill == skill]
    found: Counter = Counter()
    if not wanted:
        return found
    data = await community.read(_key(user.id), _DEFAULT)
    here = reg.areas.areas[(await areas.state(user, reg)).current].id
    dice = rng or random.Random()
    for q in wanted:
        if q.area != here or q.id not in data["active"] or q.id in data["claimed"]:
            continue
        if await user.item_quantity(q.find.item) < q.goal.target and dice.random() < q.find.chance:
            found[q.find.item] += 1
    return found


async def ready_count(user: User, registry: Registry | None = None) -> int:
    return sum(1 for s in await status(user, None, registry) if s.state == READY)


async def claim(user: User, quest_id: str, registry: Registry | None = None, rng: random.Random | None = None) -> QuestStatus:
    """Pay a finished quest once: bits, items and, for some, a smithing part. A GameRuleError unless it is ready."""
    reg = registry or get_registry()
    try:
        quest = rules(reg).quest(quest_id)
    except StopIteration:
        raise GameRuleError("There is no such quest.") from None
    current = next(s for s in await status(user, quest.area, reg) if s.quest.id == quest_id)
    if current.state == CLAIMED:
        raise GameRuleError("You already claimed that quest.")
    if current.state != READY:
        raise GameRuleError("That quest is not finished yet.")

    def mark(doc: dict) -> bool:
        if quest_id in doc["claimed"]:
            return False
        doc["claimed"].append(quest_id)
        doc["active"].pop(quest_id, None)
        return True

    # (marked claimed first, in one atomic step: two clicks at once pay once)
    if not await community.update(_key(user.id), _DEFAULT, mark):
        raise GameRuleError("You already claimed that quest.")
    if quest.find is not None:  # the quest item is handed in and gone (a quest item can never be sold or traded away)
        await user.remove_item(quest.find.item, quest.goal.target)
    bits = reward_bits(quest, reg)
    if bits:
        await user.add_bits(bits)
    for item_id, qty in quest.reward.items.items():
        await user.add_item(item_id, qty)
    part = None
    if quest.reward.part and reg.smithing is not None:
        part = await smithing.roll_part(user, reg.areas.area_index(quest.area) + 1, rng or random.Random(), registry=reg)
    if quest.reward.named:
        part = await named_weapons.give_part(user, reg.named_weapons.part(quest.reward.named), rng or random.Random(), reg)
    return QuestStatus(quest, CLAIMED, current.target, current.target, bits, part_line=smithing.part_line(part, reg) if part else "")
