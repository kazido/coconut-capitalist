"""tools go to two parts: accent parts become base or trim parts, smithed tools lose their accent part

Every loose `part_accent` instance becomes a `part_base` or a `part_trim` (alternating by instance id, so it is deterministic and
splits evenly); tier, restricted flag and traits stay. Every tool's `parts` JSON drops its `accent` key (that part's trait goes with it).

Revision ID: 0019
Revises: 0018
"""
import json

from alembic import op
import sqlalchemy as sa


revision = '0019'
down_revision = '0018'
branch_labels = None
depends_on = None


def convert(conn) -> None:
    rows = conn.execute(sa.text("SELECT id FROM item_instances WHERE template_id = 'part_accent' ORDER BY id")).fetchall()
    for n, (instance_id,) in enumerate(rows):
        new = "part_base" if n % 2 == 0 else "part_trim"
        conn.execute(sa.text("UPDATE item_instances SET template_id = :t WHERE id = :id"), {"t": new, "id": instance_id})
    tools = conn.execute(sa.text("SELECT id, parts FROM item_instances WHERE parts IS NOT NULL AND parts != 'null'")).fetchall()
    for instance_id, parts in tools:
        data = json.loads(parts) if isinstance(parts, str) else parts
        if isinstance(data, dict) and "accent" in data:
            del data["accent"]
            conn.execute(sa.text("UPDATE item_instances SET parts = :p WHERE id = :id"), {"p": json.dumps(data), "id": instance_id})


def upgrade() -> None:
    convert(op.get_bind())


def downgrade() -> None:
    pass
