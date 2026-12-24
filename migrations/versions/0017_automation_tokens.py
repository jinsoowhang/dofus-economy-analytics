"""Store account automation token hashes and write receipts.

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "automation_tokens",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.String(40), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("secret_hash", sa.String(64), nullable=False),
        sa.Column("scopes", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_automation_tokens_owner_id", "automation_tokens", ["owner_id"])
    op.create_table(
        "automation_audit",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.String(40), nullable=False),
        sa.Column("token_id", sa.Uuid(), sa.ForeignKey("automation_tokens.id"), nullable=False),
        sa.Column("endpoint", sa.String(255), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rows_changed", sa.Integer(), nullable=False),
        sa.Column("preview_hash", sa.String(64)),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_automation_audit_token_id", "automation_audit", ["token_id"])
    op.create_index("ix_automation_audit_owner_id", "automation_audit", ["owner_id"])


def downgrade() -> None:
    op.drop_table("automation_audit")
    op.drop_table("automation_tokens")
