"""Compare active application recipes with the same pinned data used by import."""

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from dofus_touch_economy.dofus_sync import DATASET, DofusRelease
from dofus_touch_economy.models import ImportBatch, Recipe, RecipeIngredient, SourceRecord


@dataclass(frozen=True)
class Ingredient:
    identity: str | None
    display_name: str | None
    source_name: str
    position: int
    quantity: int


@dataclass(frozen=True)
class PinnedRecipe:
    name: str
    profession: str
    required_level: int | None
    ingredients: tuple[Ingredient, ...]


def release_recipes(release: DofusRelease) -> dict[str, PinnedRecipe]:
    def item_name(item_id: int) -> str:
        return release.items[item_id]["name"]["en"]

    return {
        f"dofus:{row['resultId']}": PinnedRecipe(
            item_name(row["resultId"]),
            release.jobs[row["jobId"]],
            row["resultLevel"],
            tuple(
                Ingredient(
                    f"dofus:{item_id}", item_name(item_id), item_name(item_id), position, qty
                )
                for position, (item_id, qty) in enumerate(
                    zip(row["ingredientIds"]["Array"], row["quantities"]["Array"], strict=True), 1
                )
            ),
        )
        for row in release.recipes
    }


def recipe_differences(actual: dict[str, PinnedRecipe], expected: dict[str, PinnedRecipe]) -> list:
    differences = []
    for identity in sorted(actual.keys() | expected.keys()):
        left = asdict(actual[identity]) if identity in actual else {}
        right = asdict(expected[identity]) if identity in expected else {}
        for field in sorted(left.keys() | right.keys()):
            if left.get(field) != right.get(field):
                differences.append(
                    {
                        "item": identity,
                        "name": right.get("name") or left.get("name"),
                        "field": field,
                        "hosted": left.get(field),
                        "dataset": right.get(field),
                    }
                )
    return differences


def audit_pinned_recipes(session: Session, release: DofusRelease, *, verify: bool = False) -> dict:
    if verify:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
    batch = session.scalar(
        select(ImportBatch)
        .where(ImportBatch.dataset == DATASET, ImportBatch.status == "completed")
        .order_by(ImportBatch.id.desc())
        .limit(1)
    )
    expected = release_recipes(release)
    actual: dict[str, PinnedRecipe] = {}
    metadata_differences = []
    recipes = []
    if batch is not None:
        recipes = list(
            session.scalars(
                select(Recipe)
                .join(Recipe.source_record)
                .where(SourceRecord.import_batch_id == batch.id)
                .options(
                    joinedload(Recipe.crafted_item),
                    joinedload(Recipe.source_record),
                    selectinload(Recipe.ingredients).joinedload(RecipeIngredient.item),
                )
            )
        )
    for recipe in recipes:
        item = recipe.crafted_item
        identity = item.identity_category
        if identity in actual:
            metadata_differences.append(
                {"item": identity, "field": "duplicate_recipe", "hosted": True, "dataset": False}
            )
        payload = json.loads(recipe.source_record.raw_payload_json)
        if payload.get("release") != release.version:
            metadata_differences.append(
                {
                    "item": identity,
                    "field": "source_release",
                    "hosted": payload.get("release"),
                    "dataset": release.version,
                }
            )
        source_level = payload.get("requiredProfessionLevel")
        actual[identity] = PinnedRecipe(
            item.display_name,
            recipe.profession,
            source_level if type(source_level) is int else None,
            tuple(
                Ingredient(
                    row.item.identity_category if row.item else None,
                    row.item.display_name if row.item else None,
                    row.raw_name,
                    row.position,
                    row.quantity,
                )
                for row in recipe.ingredients
            ),
        )
    differences = metadata_differences + recipe_differences(actual, expected)
    if batch is None or batch.filename != f"dofus3-{release.version}.json":
        differences.append(
            {
                "item": None,
                "field": "release",
                "hosted": batch.filename if batch else None,
                "dataset": release.version,
            }
        )
    if batch is None or batch.checksum != release.checksum:
        differences.append(
            {
                "item": None,
                "field": "checksum",
                "hosted": batch.checksum if batch else None,
                "dataset": release.checksum,
            }
        )
    checked_at = datetime.now(UTC)
    if verify and not differences:
        for recipe in recipes:
            recipe.verified_at = checked_at
        session.commit()
    elif verify:
        session.rollback()
    return {
        "dataset_version": release.version,
        "hosted_recipe_count": len(recipes),
        "dataset_recipe_count": len(expected),
        "checked_at": checked_at.isoformat(),
        "verified": verify and not differences,
        "differences": differences,
    }
