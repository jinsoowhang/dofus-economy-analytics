"""Record PC recipe verification and invalidate it after changes.

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

_TRIGGERS = {
    "recipe_verification_recipe": (
        "AFTER UPDATE OF crafted_item_id, profession, source_record_id ON recipes",
        "id = NEW.id",
    ),
    "recipe_verification_ingredient_insert": (
        "AFTER INSERT ON recipe_ingredients",
        "id = NEW.recipe_id",
    ),
    "recipe_verification_ingredient_update": (
        "AFTER UPDATE OF recipe_id, item_id, position, quantity, raw_name ON recipe_ingredients",
        "id IN (OLD.recipe_id, NEW.recipe_id)",
    ),
    "recipe_verification_ingredient_delete": (
        "AFTER DELETE ON recipe_ingredients",
        "id = OLD.recipe_id",
    ),
    "recipe_verification_item": (
        "AFTER UPDATE OF display_name, identity_category ON items "
        "WHEN OLD.display_name IS NOT NEW.display_name "
        "OR OLD.identity_category IS NOT NEW.identity_category",
        "crafted_item_id = NEW.id OR id IN "
        "(SELECT recipe_id FROM recipe_ingredients WHERE item_id = NEW.id)",
    ),
    "recipe_verification_source": (
        "AFTER UPDATE OF raw_payload_json, import_batch_id ON source_records",
        "source_record_id = NEW.id",
    ),
}


def upgrade() -> None:
    op.add_column("recipes", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
    for name, (event, predicate) in _TRIGGERS.items():
        op.execute(
            f"CREATE TRIGGER {name} {event} BEGIN "
            f"UPDATE recipes SET verified_at = NULL WHERE ({predicate}) "
            "AND verified_at IS NOT NULL; "
            "END"
        )


def downgrade() -> None:
    for name in _TRIGGERS:
        op.execute(f"DROP TRIGGER {name}")
    op.drop_column("recipes", "verified_at")
