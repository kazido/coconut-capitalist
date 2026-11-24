"""Turn a player's inventory into display lines. Pure functions of data, no Discord."""

from cococap import emojis
from cococap.models.instance import ItemInstance
from cococap.registry import get_registry
from cococap.services import named_weapons, smithing

PER_PAGE = 15


def _stack_rows(items: dict[str, int], filter: str | None = None) -> list[tuple]:
    """(sort name, key "item:<id>", line) per stack. Ids missing from the registry are still listed, never crash."""
    reg = get_registry()
    needle = filter.lower() if filter else None
    rows = []
    for item_id, quantity in items.items():
        if quantity <= 0:
            continue
        item = reg.find_item(item_id)
        if item is None:
            if needle is None or needle in item_id.lower():
                rows.append((item_id, f"item:{item_id}", f"{emojis.icon('unknown', '❔')} {quantity:,} {item_id} *(unknown item)*"))
            continue
        if needle and not any(
            needle in field for field in (item.name.lower(), item.id, item.skill or "", item.category)
        ):
            continue
        line = f"{item.emoji or emojis.icon('pip', '▫️')} {quantity:,} {item.name}"
        rows.append((item.name.lower(), f"item:{item.id}", line))
    return sorted(rows)


def inventory_lines(items: dict[str, int], filter: str | None = None) -> list[str]:
    """One display line per stack in `items` ({item_id: quantity}), sorted by item name.

    `filter` matches (case-insensitively) an item's name, id, skill or category.
    """
    return [line for _, _, line in _stack_rows(items, filter)]


# How a kind reads in a smithed tool's name when its id alone is not enough ("can" -> "Watering Can").
KIND_NAMES = {"can": "Watering Can", "battleaxe": "Battle Axe", "mace": "Mace and Board", "orb": "Tome"}  # (the Tome keeps its old id "orb")


def kind_name(kind: str) -> str:
    return KIND_NAMES.get(kind, kind.replace("_", " ").title())


def tier_name(instance: ItemInstance, kind: str) -> str | None:
    """A smithed tool is named by its parts' tiers in slot order, e.g. "8/8/8 Pickaxe" or "5/7 Wand", so the name says what it is
    (the template's "Starter Sword" name would stay on a maxed weapon). None for the game's free starters (no smith) and old tools
    without parts: those keep the template name."""
    if not instance.parts or instance.smith_id is None:
        return None
    order = [s for s in smithing.slots_for(kind) if s in instance.parts] or list(instance.parts)
    tiers = "/".join(str(int(instance.parts[s].get("tier", 1))) for s in order)
    # A named weapon (configs/named_weapons.toml) is named by its weapon: "5/6 Sanguine Sword".
    return f"{tiers} {named_weapons.weapon_name(instance) or kind_name(kind)}"


def instance_label(instance: ItemInstance) -> str:
    """e.g. "3/3/1 Pickaxe [Soloist]" for a smithed tool, or the template name for anything else."""
    reg = get_registry()
    template = reg.item(instance.template_id)
    enchants = ", ".join(
        f"{reg.enchants[e].name if e in reg.enchants else e}"
        + (f" {lvl}" if lvl > 1 else "")
        for e, lvl in sorted(instance.enchants.items())
    )
    name = (tier_name(instance, template.tool.kind) if template.tool else None) or template.name
    return name + (f" [{enchants}]" if enchants else "")


def instance_lines(instances: list[ItemInstance], equipped_ids: set[int], filter: str | None = None) -> list[str]:
    reg = get_registry()
    needle = filter.lower() if filter else None
    rows = []
    for inst in instances:
        template = reg.find_item(inst.template_id)
        if template is None:
            continue
        label = instance_label(inst)
        if needle and not any(
            needle in field for field in (label.lower(), template.id, template.skill or "", "tool")
        ):
            continue
        mark = f" {emojis.icon('check', '✅')}" if inst.id in equipped_ids else ""
        rows.append((label.lower(), f"{template.emoji or emojis.icon('sword', '🗡️')} {label}{mark}"))
    return [line for _, line in sorted(rows)]




def _part_rows(instances: list[ItemInstance]) -> list[tuple]:
    reg = get_registry()
    rows = []
    for inst in instances:
        if not inst.template_id.startswith("part_") or reg.find_item(inst.template_id) is None:
            continue
        tier = int(inst.rolled.get("tier", 1))
        traits = smithing.trait_icons(inst.traits, reg.smithing)
        label = smithing.part_label(
            inst.template_id.removeprefix("part_"), tier, bool(inst.rolled.get("restricted")), smithing.element_of(inst), named=smithing.named_name(inst)
        )
        slot = inst.template_id.removeprefix("part_")
        icon = emojis.for_id("item", f"part_{slot}_t{tier}", reg.item(inst.template_id).emoji) or "🧩"
        rows.append(((inst.template_id, -tier), f"part:{inst.id}", f"{icon} {label} {traits}"))
    return sorted(rows)


def part_lines(instances: list[ItemInstance]) -> list[str]:
    """Smithing parts (unique instances: base, trim) as inventory lines, e.g. "Base Part (T2) 💪"."""
    return [line for _, _, line in _part_rows(instances)]


def _tool_rows(instances: list[ItemInstance], equipped_ids: set[int]) -> list[tuple]:
    """Tools (equipped ones get a check mark), as ("tool:<instance id>") rows sorted by name."""
    reg = get_registry()
    rows = []
    for inst in instances:
        template = reg.find_item(inst.template_id)
        if template is None or template.tool is None:
            continue
        label = instance_label(inst)
        mark = f" {emojis.icon('check', '✅')}" if inst.id in equipped_ids else ""
        rows.append((label.lower(), f"tool:{inst.id}", f"{template.emoji or emojis.icon('sword', '🗡️')} {label}{mark}"))
    return sorted(rows)


def inventory_entries(items: dict[str, int], instances: list[ItemInstance], equipped_ids: frozenset[int] | set[int] = frozenset()) -> list[tuple[str, str]]:
    """(key, line) for everything the Inventory page lists, in page order: stacks ("item:<id>"), tools ("tool:<instance id>",
    equipped ones checked), then parts ("part:<instance id>")."""
    return [(key, line) for _, key, line in _stack_rows(items)] + [(key, line) for _, key, line in _tool_rows(instances, set(equipped_ids))] \
        + [(key, line) for _, key, line in _part_rows(instances)]
