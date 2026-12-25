"""Capture Tal Kasha listing evidence without altering legacy listings.

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "listing_cost_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.String(40), nullable=False),
        sa.Column("uuid", sa.Uuid(), nullable=False, unique=True),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("items.id"), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=False),
    )
    op.create_table(
        "comparable_asks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.String(40), nullable=False),
        sa.Column("uuid", sa.Uuid(), nullable=False, unique=True),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("items.id"), nullable=False),
        sa.Column("asking_price", sa.Integer(), nullable=False),
        sa.Column("roll_label", sa.String(100)),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("asking_price > 0", name="ck_comparable_ask_positive"),
    )
    op.create_table(
        "listing_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.String(40), nullable=False),
        sa.Column("listing_uuid", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("items.id"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("original_listed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approximate_since", sa.DateTime(timezone=True)),
        sa.Column("previous_price", sa.Integer()),
        sa.Column("asking_price", sa.Integer()),
        sa.Column("roll_label", sa.String(100)),
        sa.Column("cost_snapshot_id", sa.Integer(), sa.ForeignKey("listing_cost_snapshots.id")),
        sa.Column("comparable_ask_id", sa.Integer(), sa.ForeignKey("comparable_asks.id")),
        sa.CheckConstraint(
            "kind IN ('listed','repriced','sold','withdrawn','relisted',"
            "'sale_reversed','listing_reversed')",
            name="ck_listing_event_kind",
        ),
    )
    for table in ("listing_cost_snapshots", "comparable_asks", "listing_events"):
        op.create_index(f"ix_{table}_owner_id", table, ["owner_id"])
    op.create_index("ix_comparable_asks_item_id", "comparable_asks", ["item_id"])
    op.create_index("ix_listing_events_listing_uuid", "listing_events", ["listing_uuid"])


def downgrade() -> None:
    op.drop_table("listing_events")
    op.drop_table("comparable_asks")
    op.drop_table("listing_cost_snapshots")
