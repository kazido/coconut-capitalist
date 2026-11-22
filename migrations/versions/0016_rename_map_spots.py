"""rename 28 map spots (locations) whose area changed in the map world

The map world (docs/plans/map-world.md) moved each skill's spots to the areas that host it, so 28 spots got names and ids that fit
their new area. Saved state holds location ids as plain strings: where you last set each skill (users.settings -> zones), the
water you fish and your crab pots' waters (user_skills.data), and shared state (community_state.data). Every JSON string equal
to an old id becomes the new id, and stat names that contain an old id as a whole token are renamed (summed into an existing
row of the new name). The map is copied here so this migration does not depend on the configs.

Revision ID: 0016
Revises: 0015
"""
import json
import re

from alembic import op
import sqlalchemy as sa


revision = '0016'
down_revision = '0015'
branch_labels = None
depends_on = None

RENAMED = {
    "slimy_burrow": "scrap_shaft",
    "gumdrop_quarry": "rivet_pit",
    "duskstone_quarry": "sewer_dig",
    "glassfall_caverns": "vault_tunnels",
    "scrapheap_tunnels": "starglass_mine",
    "foundry_depths": "crown_quarry",
    "subway_catacombs": "void_drift",
    "clockwork_vaults": "nullstone_pit",
    "oilslick_canal": "lock_basin",
    "rustwater_reservoir": "fountain_square",
    "cadrega_canals": "comet_pond",
    "grand_harbor": "crown_harbor",
    "slimewood_thicket": "cloudpine_grove",
    "jellybough_grove": "breeze_thicket",
    "duskthorn_scrub": "silverleaf_wood",
    "oasis_palms": "royal_gardens",
    "rustleaf_woods": "ashen_wood",
    "cogbark_copse": "null_copse",
    "slimeside_garden": "alley_plots",
    "meadow_farmstead": "wall_farm",
    "dusk_terraces": "floating_furrows",
    "oasis_orchard": "wind_orchard",
    "scrapyard_allotments": "dark_allotments",
    "hydroponic_bays": "echo_beds",
    "canal_alleys": "gale_cliffs",
    "clockwork_district": "sky_ruins",
    "cloud_ridge": "rift_edge",
    "storm_garden": "shadow_garden",
}
_TOKEN = re.compile(r"(?<![a-z0-9])(" + "|".join(RENAMED) + r")(?![a-z0-9])")


def _swap(value):
    """The JSON value with every string equal to an old id (values AND keys) swapped for the new id."""
    if isinstance(value, str):
        return RENAMED.get(value, value)
    if isinstance(value, list):
        return [_swap(v) for v in value]
    if isinstance(value, dict):
        return {RENAMED.get(k, k): _swap(v) for k, v in value.items()}
    return value


def _rewrite(conn, table: str, column: str, keys: tuple[str, ...]) -> None:
    rows = conn.execute(sa.text(f"SELECT {', '.join(keys)}, {column} FROM {table} WHERE {column} IS NOT NULL")).fetchall()
    for *key, raw in rows:
        data = json.loads(raw) if isinstance(raw, str) else raw
        new = _swap(data)
        if new != data:
            where = " AND ".join(f"{k} = :{k}" for k in keys)
            conn.execute(sa.text(f"UPDATE {table} SET {column} = :v WHERE {where}"), {"v": json.dumps(new), **dict(zip(keys, key, strict=True))})


def rename_spots(conn) -> None:
    _rewrite(conn, "users", "settings", ("discord_id",))
    _rewrite(conn, "user_skills", "data", ("user_id", "skill"))
    _rewrite(conn, "community_state", "data", ("key",))
    for user_id, name, value in conn.execute(sa.text("SELECT user_id, name, value FROM user_stats")).fetchall():
        new = _TOKEN.sub(lambda m: RENAMED[m.group(1)], name)
        if new == name:
            continue
        conn.execute(sa.text("DELETE FROM user_stats WHERE user_id = :u AND name = :n"), {"u": user_id, "n": name})
        existing = conn.execute(sa.text("SELECT value FROM user_stats WHERE user_id = :u AND name = :n"), {"u": user_id, "n": new}).scalar()
        if existing is None:
            conn.execute(sa.text("INSERT INTO user_stats (user_id, name, value) VALUES (:u, :n, :v)"), {"u": user_id, "n": new, "v": value})
        else:
            conn.execute(sa.text("UPDATE user_stats SET value = :v WHERE user_id = :u AND name = :n"), {"u": user_id, "n": new, "v": existing + value})


def upgrade() -> None:
    rename_spots(op.get_bind())


def downgrade() -> None:
    pass  # (forward only, like the other data migrations)
