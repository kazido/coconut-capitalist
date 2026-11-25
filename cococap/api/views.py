"""Turn game objects into the plain JSON the client draws. Read-only: nothing here changes the game."""

import re
from collections.abc import Mapping

from cococap.registry import Item, get_registry
from cococap.services.mining import MineRun
from cococap import flair

_TOKEN = re.compile(r"<(a?):\w+:(\d+)>")


def icon(emoji: str | None) -> dict:
    """An emoji as the client can show it: a picture URL for the bot's own emoji (Discord's CDN), else the plain glyph."""
    match = _TOKEN.search(emoji or "")
    if match:
        animated, eid = match.groups()
        return {"url": f"https://cdn.discordapp.com/emojis/{eid}.{'gif' if animated else 'png'}?size=96&quality=lossless", "text": None}
    return {"url": None, "text": emoji or None}


def art_names(item: Item) -> list[str]:
    """The bundled art files this item may use, best first (the same names as the bot's emoji, see `cococap.emojis`): its own,
    then its base item's (a starred variant), then the shared quest-item icon. The client shows the first one it has in
    app/public/art and falls back to `icon` (Discord's CDN or the plain emoji)."""
    names = [item.id]
    if item.star_of:
        names.append(item.star_of)
    if item.is_quest:
        names.append("ui_quest_item")
    if item.category == "part":  # a part's art is per tier (part_base_t3); the template itself has none
        names.append(f"{item.id}_t1")
    return names


def item_view(item: Item, quantity: int | None = None) -> dict:
    """An item for the app. A starred variant's name is its base item's (the app draws the `stars` on the item's art instead of
    "Copper Ore ★★"); server text (logs, the bot's messages) keeps the marks in the name."""
    name = get_registry().item(item.star_of).name if item.star_of else item.name
    view = {"id": item.id, "name": name, "rarity": item.rarity, "category": item.category, "icon": icon(item.emoji),
            "art": art_names(item), "rare": flair.level(item), "stars": item.stars, "skill": item.skill,
            "value": item.sell_price}
    if quantity is not None:
        view["quantity"] = quantity
    return view


def plain_text(text: str) -> str:
    """Config text without Discord's custom-emoji tokens (the app draws its own art)."""
    return " ".join(_TOKEN.sub("", text or "").split())


def stack_views(stacks: Mapping[str, int]) -> list[dict]:
    """Item stacks, rarest first, then by name. Unknown ids (an item removed from the configs) are skipped, as the bot does."""
    reg = get_registry()
    items = []
    for item_id, quantity in stacks.items():
        if quantity <= 0:
            continue
        try:
            items.append(item_view(reg.item(item_id), quantity))
        except KeyError:
            continue
    items.sort(key=lambda v: (-v["rarity"], v["name"]))
    return items


def site_name(run: MineRun) -> str:
    place = next((loc for loc in run.registry.locations.get("mining", []) if loc.id == run.site.id), None)
    return place.name if place else run.site.id


def run_view(run: MineRun) -> dict:
    """Everything the mine page shows: the rows ahead as they feel from above, the last rows dug, pressure, supplies and the haul."""
    d = run.rules.descent
    columns = run.rules.columns
    ahead = []
    if not run.finished:
        best, vents = run.best_columns(), run.vent_columns()
        for depth in range(run.depth, min(run.depth + d.lookahead, run.floor)):
            feels, cells = run.feel(depth), run.row(depth)
            row = []
            for col in range(columns):
                cell = {"feel": feels[col]}
                if depth == run.depth:
                    cell["best"], cell["vent"] = col in best, col in vents
                if (depth, col) in run.pinged and cells[col]:
                    cell["item"] = item_view(run.registry.item(cells[col][0]), cells[col][1])
                row.append(cell)
            ahead.append({"depth": depth, "cells": row})
    dug = []
    for past in run.history[-4:]:
        row = []
        for col in range(columns):
            cell = {"sign": past.kinds[col] if col < len(past.kinds) else "ore", "dug": col in past.dug}
            if col in past.dug and past.cells[col]:
                cell["item"] = item_view(run.registry.item(past.cells[col][0]), past.cells[col][1])
            row.append(cell)
        dug.append({"depth": past.depth, "cells": row})
    warning = run.warning
    return {
        "site": {"id": run.site.id, "name": site_name(run)},
        "mine_type": {"id": run.mine_type.id, "name": run.mine_type.name, "description": run.mine_type.description},
        "depth": run.depth,
        "floor": run.floor,
        "columns": columns,
        "cursors": sorted(run.cursors),
        "pressure": round(run.danger, 1),
        "risk": round(run.risk, 4),
        "warning": {"name": warning.name, "emoji": warning.emoji},
        "braces": run.braces,
        "bombs": run.bombs,
        "magnet": run.magnet_active,
        "ping": run.ping_armed and not run.ping_used,
        "second_wind": run.second_wind_held,
        "milestones": [m.row for m in d.milestones],
        "ahead": ahead,
        "dug": dug,
        "haul": stack_views(run.haul),
        "finished": run.finished,
        "outcome": run.outcome,
        "strike": {"shave": d.strike_shave, "window": d.strike_window, "seconds": d.strike_seconds,
                   "chain_window": d.chain_window, "chain_cap": d.chain_cap},
    }


def dig_view(result) -> dict:
    """What one dig did, for the client's little popups (found ore, a vent, a collapse...)."""
    return {
        "found": stack_views(result.found),
        "collapsed": result.collapsed,
        "wyrmhole": result.wyrmhole,
        "bombed": result.bombed,
        "lost": stack_views(result.lost),
        "vented": result.vented,
        "caches": result.caches,
        "vault": stack_views(result.vault),
        "milestone": result.milestone.row if result.milestone else None,
        "second_wind": result.second_wind,
        "lifeline": result.lifeline,
        "chain": result.chain,
        "crit": result.crit,
    }
