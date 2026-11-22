"""the four skill spirits become element spirits: every old spirit a player held turns into one random element spirit

Owner decision 2026-11-22 (docs/plans/forge-imbuing.md): Spirit of the Fields / Sea / Forest / Mines are cut; the six element spirits
(Fire, Frost, Light, Shadow, Earth, Storm) are traded to the wizards to imbue weapon parts. Each old spirit (any star) becomes ONE element
spirit, the element picked at random (seeded by player, so a re-run gives the same result). Pets that already carry a skill spirit keep
their bonus: that lives in the pet house, not in user_items.

Revision ID: 0017
Revises: 0016
"""
import random

from alembic import op
import sqlalchemy as sa


revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None

OLD = [f"spirit_of_the_{name}{suffix}" for name in ("fields", "sea", "forest", "mines") for suffix in ("", "_s2", "_s3")]
NEW = ["spirit_of_fire", "spirit_of_frost", "spirit_of_light", "spirit_of_shadow", "spirit_of_earth", "spirit_of_storm"]


def upgrade() -> None:
    conn = op.get_bind()
    listed = ",".join(f"'{i}'" for i in OLD)
    holders = conn.execute(
        sa.text(f"SELECT user_id, SUM(quantity) FROM user_items WHERE item_id IN ({listed}) AND quantity > 0 GROUP BY user_id")
    ).fetchall()
    for user_id, total in holders:
        rng = random.Random(f"element-spirits:{user_id}")
        got: dict[str, int] = {}
        for _ in range(int(total)):
            pick = rng.choice(NEW)
            got[pick] = got.get(pick, 0) + 1
        for item_id, quantity in got.items():
            conn.execute(
                sa.text("INSERT INTO user_items (user_id, item_id, quantity) VALUES (:u, :i, :q) "
                        "ON CONFLICT(user_id, item_id) DO UPDATE SET quantity = quantity + :q"),
                {"u": user_id, "i": item_id, "q": quantity},
            )
    conn.execute(sa.text(f"DELETE FROM user_items WHERE item_id IN ({listed})"))


def downgrade() -> None:
    pass  # the element spirits stay; the old spirits no longer exist
