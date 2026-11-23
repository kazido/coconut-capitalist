"""cut the Familiar Orbs: pets are found in the wild now, and whoever held orbs is refunded their shop price in bits

Pets used to hatch from Lesser, standard and Greater Familiar Orbs (docs/plans/wild-pets.md). Every orb a player held becomes its
shop price in bits (prices are copied here so this migration does not depend on the configs); the stacks are deleted. Saved pet
houses keep working: the old `target` and `misses` fields are simply ignored now.

Revision ID: 0018
Revises: 0017
"""
from alembic import op
import sqlalchemy as sa


revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None

REFUND = {"key_orb_lesser": 150_000, "key_orb_familiar": 1_500_000, "key_orb_greater": 15_000_000}  # bits each (the shop price)


def upgrade() -> None:
    conn = op.get_bind()
    ids = ",".join(f"'{i}'" for i in REFUND)
    for user_id, item_id, quantity in conn.execute(sa.text(f"SELECT user_id, item_id, quantity FROM user_items WHERE item_id IN ({ids}) AND quantity > 0")).fetchall():
        conn.execute(sa.text("UPDATE users SET purse = purse + :bits WHERE discord_id = :u"), {"bits": REFUND[item_id] * quantity, "u": user_id})
    conn.execute(sa.text(f"DELETE FROM user_items WHERE item_id IN ({ids})"))


def downgrade() -> None:
    pass  # the bits stay; the orbs no longer exist
