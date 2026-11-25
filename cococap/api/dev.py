"""Dev tools for testing the app: a one-click dev account and cheat buttons (give bits, items, tools, levels, sail anywhere).

Only on when the server runs with APP_DEV=1 (`./play` sets it; a hosted server never should). Even then every cheat works only on the
dev account's save (DEV_ID), never on a real player's, so a mis-set flag cannot hand a real save free bits. The dev save is an ordinary
save, so every rule the game applies to players applies to it too: the cheats only skip the grind.
"""

import json
import os
import re
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from cococap.api.auth import Player, current_user
from cococap.api.views import icon, item_view
from cococap.db import get_database
from cococap.db.tables import AppAccountRow, Base
from cococap.errors import GameRuleError
from cococap.registry import get_registry
from cococap.registry.loader import CONFIG_DIR
from cococap.registry.models import PART_TIERS, HandMap
from cococap.services import app_accounts, areas, community, smithing
from cococap.services.equipment import skill_for_tool
from cococap.user import SKILL_MODELS, User

router = APIRouter(prefix="/dev", tags=["dev"])

DEV_ID = 900_000_000_000_000_001  # the dev save (not a real Discord id: real ones are ~1e17-1e18 snowflakes, this one is fixed and fake)
DEV_USERNAME = "devplayer"
FRESH_ID = DEV_ID + 1  # the "New player" test save: wiped on every log-in, so it always starts like a brand-new account
FRESH_USERNAME = "newplayer"
MAX_LEVEL = 100
MAPS_DIR = CONFIG_DIR / "maps"


def enabled() -> bool:
    return os.getenv("APP_DEV", "").strip() == "1"


async def dev_player(player: Player = Depends(current_user)) -> Player:
    """The caller, if dev tools are on AND they are logged in as the dev account. 404 otherwise, so a normal server shows nothing."""
    if not enabled() or player.user.id != DEV_ID:
        raise HTTPException(status_code=404, detail="Not found.")
    return player


async def _wipe(user_id: int) -> None:
    """Delete every row of this save, in every table that points at the player (children first), then the player row itself."""
    async with get_database().session() as session:
        for table in reversed(Base.metadata.sorted_tables):
            for col in table.columns:
                if any(fk.column.table.name == "users" for fk in col.foreign_keys):
                    await session.execute(table.delete().where(col == user_id))
        users = Base.metadata.tables["users"]
        await session.execute(users.delete().where(users.c.discord_id == user_id))


@router.post("/login")
async def dev_login(fresh: bool = False) -> dict:
    """Log in as the dev account (or, fresh=1, the New player account, reset to a brand-new save each time). No password: dev mode only."""
    if not enabled():
        raise HTTPException(status_code=404, detail="Not found.")
    uid, username, name = (FRESH_ID, FRESH_USERNAME, "New Player") if fresh else (DEV_ID, DEV_USERNAME, "Dev")
    if fresh:
        await _wipe(uid)
    user = await User.get(uid)
    if user.name == "unnamed user":
        await user.set_name(name)
    now = time.time()
    async with get_database().session() as session:
        if await session.get(AppAccountRow, username) is None:
            session.add(AppAccountRow(username=username, password_hash="!dev", discord_id=uid, created=now))  # (no hash matches "!dev")
            await session.flush()
        token = await app_accounts._new_session(session, uid, now)
    return {"token": token, "username": username}


@router.get("/catalog")
async def catalog(player: Player = Depends(dev_player)) -> dict:
    """What the dev page can hand out: every stackable item, the tool kinds and tiers, the skills and the areas."""
    reg = get_registry()
    items = [item_view(i) for i in reg.items.values() if not i.is_instance]
    items.sort(key=lambda v: (v["category"], v["rarity"], v["name"]))
    st = await areas.state(player.user)
    return {
        "items": items,
        "tool_kinds": list(smithing.KINDS),
        "tool_tiers": PART_TIERS,
        "skills": list(SKILL_MODELS),
        "max_level": MAX_LEVEL,
        "areas": [{"id": a.id, "name": a.name, "icon": icon(a.emoji), "art": [f"area_{a.id}"]} for a in reg.areas.areas],
        "ship": {"tier": st.tier, "max_tier": len(reg.areas.ship_tiers), "current": st.current, "highest": st.highest},
    }


class Amount(BaseModel):
    currency: str = "bits"  # bits, tokens or luckbucks
    amount: int


@router.post("/money")
async def money(body: Amount, player: Player = Depends(dev_player)) -> dict:
    """Add (or, negative, take away, never below 0) bits, tokens or luckbucks."""
    user = player.user
    await user.refresh()
    have = {"bits": user.purse, "tokens": user.tokens, "luckbucks": user.luckbucks}.get(body.currency)
    if have is None:
        raise GameRuleError("Currency is bits, tokens or luckbucks.")
    change = max(body.amount, -have)
    add = {"bits": user.add_bits, "tokens": user.add_tokens, "luckbucks": user.add_luckbucks}[body.currency]
    if change:
        await add(change)
    return {"ok": True, "changed": change}


class Give(BaseModel):
    item_id: str
    quantity: int = Field(default=1, ge=-1_000_000, le=1_000_000)


@router.post("/item")
async def give_item(body: Give, player: Player = Depends(dev_player)) -> dict:
    """Give (or, negative, take away) a stack of an item."""
    reg = get_registry()
    item = reg.find_item(body.item_id)
    if item is None:
        raise GameRuleError("No such item.")
    if item.is_instance:
        raise GameRuleError("That is a tool: use Give tool.")
    user = player.user
    if body.quantity > 0:
        await user.add_item(item.id, body.quantity)
    elif body.quantity < 0:
        have = await user.item_quantity(item.id)
        if have:
            await user.remove_item(item.id, min(have, -body.quantity))
    return {"ok": True, "have": await user.item_quantity(item.id)}


class GiveTool(BaseModel):
    kind: str
    tier: int = Field(ge=1, le=PART_TIERS)  # the head (base / core)
    trim_tier: int | None = Field(default=None, ge=1, le=PART_TIERS)  # the handle (trim / binding); None = same as the head
    equip: bool = True


@router.post("/tool")
async def give_tool(body: GiveTool, player: Player = Depends(dev_player)) -> dict:
    """A finished tool of this kind and tier (smithing's admin grant), equipped on its skill if asked."""
    tool = await smithing.grant_tool(player.user, body.kind, body.tier, second_tier=body.trim_tier)
    skill = skill_for_tool(body.kind)
    if body.equip and skill:
        await player.user.equip(skill, tool.id)
    return {"ok": True, "id": tool.id, "equipped_on": skill if body.equip else None}


class Level(BaseModel):
    skill: str
    level: int = Field(ge=1, le=MAX_LEVEL)


@router.post("/level")
async def set_level(body: Level, player: Player = Depends(dev_player)) -> dict:
    """Set a skill (or "all") to exactly this level: xp is set to just past that level's floor."""
    names = list(SKILL_MODELS) if body.skill == "all" else [body.skill]
    for name in names:
        if name not in SKILL_MODELS:
            raise GameRuleError("No such skill.")
        xp = (await player.user.skill(name)).xp
        diff = (User.level_to_xp(body.level) + (1 if body.level > 1 else 0)) - xp  # (+1: the floor itself can round down a level)
        if diff:
            await player.user.add_xp(name, diff)
    return {"ok": True}


class Sail(BaseModel):
    area_id: str


@router.post("/area")
async def go_to_area(body: Sail, player: Player = Depends(dev_player)) -> dict:
    """Jump to any area: the ship becomes fully upgraded and every area counts as reached, so all gates by area open."""
    reg = get_registry()
    target = next((i for i, a in enumerate(reg.areas.areas) if a.id == body.area_id), None)
    if target is None:
        raise GameRuleError("There is no such area.")
    last = len(reg.areas.areas) - 1

    def jump(data: dict) -> None:
        data.update({"tier": len(reg.areas.ship_tiers), "current": target, "highest": last})

    await community.update(areas._key(player.user.id), areas._DEFAULT, jump)
    return {"ok": True}


@router.post("/cooldowns")
async def cooldowns(player: Player = Depends(dev_player)) -> dict:
    await player.user.reset_cooldowns()
    return {"ok": True}


@router.post("/clear-items")
async def clear_items(player: Player = Depends(dev_player)) -> dict:
    """Empty the dev save's stacks (tools are kept): for testing from a clean bag."""
    user = player.user
    for item_id, quantity in (await user.items()).items():
        if quantity > 0:
            try:
                await user.remove_item(item_id, quantity)
            except (KeyError, ValueError):  # (an id no longer in the configs)
                continue
    return {"ok": True}


# ---- the Map Editor (app/src/pages/MapEditor.tsx): read and write configs/maps/<id>.json ---------------------------------------
MAP_ID = re.compile(r"^[a-z][a-z0-9_]{0,40}$")


class MapSave(BaseModel):
    area: str
    name: str = ""
    width: int = Field(gt=0, le=200)
    height: int = Field(gt=0, le=200)
    ground: list[str]
    objects: list[str]
    spawn: tuple[int, int]
    npcs: dict[str, str] = Field(default_factory=dict)


@router.get("/maps")
async def list_maps(player: Player = Depends(dev_player)) -> dict:
    reg = get_registry()
    return {"maps": [{"id": m.id, "area": m.area, "name": m.name} for m in reg.world.maps.values()],
            "areas": [{"id": a.id, "name": a.name} for a in reg.areas.areas]}


@router.post("/maps/{map_id}")
async def save_map(map_id: str, body: MapSave, player: Player = Depends(dev_player)) -> dict:
    """Check the map against the legend (the same check the loader runs), then write it. The dev server reloads on the edit, so the
    world uses the new map a second later (anyone walking an area of it is sent back to its spawn)."""
    if not MAP_ID.match(map_id):
        raise GameRuleError("A map id is lower-case letters, digits and _.")
    reg = get_registry()
    m = HandMap(id=map_id, **body.model_dump())
    if problems := reg.world.problems(m, {a.id for a in reg.areas.areas}):
        raise GameRuleError("Not saved: " + "; ".join(problems[:5]))
    data = body.model_dump()
    data["spawn"] = list(m.spawn)
    MAPS_DIR.mkdir(parents=True, exist_ok=True)
    # one row per line so a git diff shows exactly what was painted
    (MAPS_DIR / f"{map_id}.json").write_text(json.dumps(data, indent=1) + "\n")
    return {"ok": True, "id": map_id}
