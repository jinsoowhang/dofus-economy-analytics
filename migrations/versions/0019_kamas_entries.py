"""Store Tal Kasha balance observations for saved crafting batches.

Revision ID: 0019
Revises: 0018
"""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "kamas_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.String(40), nullable=False),
        sa.Column("uuid", sa.Uuid(), nullable=False, unique=True),
        sa.Column("batch_uuid", sa.Uuid(), nullable=False),
        sa.Column("before_balance", sa.Integer(), nullable=False),
        sa.Column("after_balance", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner_id", "batch_uuid", name="uq_kamas_entry_owner_batch"),
        sa.CheckConstraint("before_balance >= 0 AND after_balance >= 0", name="ck_kamas_balances"),
    )
    op.create_index("ix_kamas_entries_owner_id", "kamas_entries", ["owner_id"])


def downgrade() -> None:
    op.drop_table("kamas_entries")
