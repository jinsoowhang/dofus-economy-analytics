"""Store private snapshots of Tal Kasha crafting plans.

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "crafting_plans",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("uuid", sa.Uuid(), nullable=False, unique=True),
        sa.Column("owner_id", sa.String(40), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("profession", sa.String(), nullable=False),
        sa.Column("plan_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('planned','bought','crafted','listed')", name="ck_crafting_plan_status"
        ),
    )
    op.create_index("ix_crafting_plans_owner_id", "crafting_plans", ["owner_id"])


def downgrade() -> None:
    op.drop_table("crafting_plans")
