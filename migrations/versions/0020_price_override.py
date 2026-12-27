"""Record the audit receipt for an explicit current-price override.

Revision ID: 0020
Revises: 0019
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("price_observations", sa.Column("override_audit_id", sa.Uuid()))


def downgrade() -> None:
    op.drop_column("price_observations", "override_audit_id")
