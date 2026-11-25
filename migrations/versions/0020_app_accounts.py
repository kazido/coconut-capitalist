"""app accounts: log-ins, sessions and one-time link codes for the standalone app (docs/plans/standalone-app.md)

New tables only; no existing data changes.

Revision ID: 0020
Revises: 0019
"""
from alembic import op
import sqlalchemy as sa


revision = '0020'
down_revision = '0019'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "app_accounts",
        sa.Column("username", sa.String(), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("discord_id", sa.BigInteger(), nullable=False),
        sa.Column("created", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["discord_id"], ["users.discord_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("username"),
        sa.UniqueConstraint("discord_id"),
    )
    op.create_table(
        "app_sessions",
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("discord_id", sa.BigInteger(), nullable=False),
        sa.Column("expires", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["discord_id"], ["users.discord_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("token_hash"),
    )
    op.create_index("ix_app_sessions_discord_id", "app_sessions", ["discord_id"])
    op.create_table(
        "app_link_codes",
        sa.Column("code_hash", sa.String(), nullable=False),
        sa.Column("discord_id", sa.BigInteger(), nullable=False),
        sa.Column("expires", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["discord_id"], ["users.discord_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("code_hash"),
    )
    op.create_index("ix_app_link_codes_discord_id", "app_link_codes", ["discord_id"])


def downgrade() -> None:
    op.drop_index("ix_app_link_codes_discord_id", "app_link_codes")
    op.drop_table("app_link_codes")
    op.drop_index("ix_app_sessions_discord_id", "app_sessions")
    op.drop_table("app_sessions")
    op.drop_table("app_accounts")
