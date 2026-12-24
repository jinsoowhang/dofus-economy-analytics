"""Read-only diff against the data used by Teckium's Dofus 3 job calculator."""

import argparse
import hashlib
import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import URL, create_engine, select
from sqlalchemy.orm import Session, joinedload, selectinload

from dofus_touch_economy.config import Settings
from dofus_touch_economy.dofus_sync import load_dofus_release
from dofus_touch_economy.icon_fetcher import _fetch_json
from dofus_touch_economy.models import Item, Recipe, RecipeIngredient, SourceRecord
from dofus_touch_economy.pinned_recipe_audit import (
    audit_pinned_recipes,
    recipe_differences,
    release_recipes,
)
from dofus_touch_economy.recipe_scope import recipe_dataset_clause
from dofus_touch_economy.services.recipes import recipe_profession_level
from dofus_touch_economy.worlds import WORLDS, validate_world_paths, world_settings

TECKIUM_DATA = "https://teckium.fr/dofus3/data/xp-metier/en/"


@dataclass(frozen=True)
class Ingredient:
    item_identity: str | None
    name: str
    quantity: int


@dataclass(frozen=True)
class RecipeData:
    item_name: str
    profession: str
    required_level: int | None
    ingredients: tuple[Ingredient, ...]


def _teckium_recipes(source_directory: Path | None) -> tuple[dict[str, RecipeData], str]:
    digest = hashlib.sha256()

    def load(filename: str):
        payload = (
            json.loads((source_directory / filename).read_bytes())
            if source_directory is not None
            else _fetch_json(f"{TECKIUM_DATA}{filename}", None)
        )
        digest.update(json.dumps([filename, payload], sort_keys=True).encode())
        return payload

    recipes = {}
    professions = load("metiers.json")
    seen_jobs = set()
    for job in professions:
        job_id, name, count = job["id"], job["nom"], job["recettes"]
        if type(job_id) is not int or job_id <= 0 or job_id in seen_jobs:
            raise ValueError(f"Invalid Teckium profession ID: {job_id}")
        seen_jobs.add(job_id)
        if not count:
            continue
        payload = load(f"{job_id}.json")
        rows = payload["r"]
        if count != len(rows):
            raise ValueError(f"Inconsistent Teckium recipe count for {name}")
        for item_id, item_name, level, _, _, _, ingredients in rows:
            identity = f"dofus:{item_id}"
            if identity in recipes or type(level) is not int or not 1 <= level <= 200:
                raise ValueError(f"Invalid or duplicate Teckium recipe: {item_id}")
            components = []
            for ingredient_id, quantity in ingredients:
                if type(quantity) is not int or quantity <= 0:
                    raise ValueError(f"Invalid Teckium ingredient quantity: {item_id}")
                components.append(
                    Ingredient(
                        f"dofus:{ingredient_id}", payload["i"][str(ingredient_id)][0], quantity
                    )
                )
            if not components:
                raise ValueError(f"Empty Teckium recipe: {item_id}")
            recipes[identity] = RecipeData(item_name, name, level, tuple(components))
    if not recipes:
        raise ValueError("Teckium returned no recipes")
    return recipes, digest.hexdigest()


def audit_recipes(
    session: Session, source_directory: Path | None = None, item_ids: Sequence[int] = ()
) -> dict:
    reference, checksum = _teckium_recipes(source_directory)
    local = {
        recipe.crafted_item.identity_category: recipe
        for recipe in session.scalars(
            select(Recipe)
            .where(recipe_dataset_clause(verified_only=False))
            .join(Recipe.crafted_item)
            .where(Item.identity_category.startswith("dofus:"))
            .options(
                joinedload(Recipe.crafted_item),
                joinedload(Recipe.source_record).joinedload(SourceRecord.import_batch),
                selectinload(Recipe.ingredients).joinedload(RecipeIngredient.item),
            )
        )
    }
    identities = (
        {f"dofus:{item_id}" for item_id in item_ids}
        if item_ids
        else local.keys() | reference.keys()
    )
    differences = []
    matches = 0
    for identity in sorted(identities, key=lambda value: int(value.split(":")[1])):
        recipe = local.get(identity)
        expected = reference.get(identity)
        actual = None
        if recipe is not None:
            actual = RecipeData(
                recipe.crafted_item.display_name,
                recipe.profession,
                recipe_profession_level(recipe),
                tuple(
                    Ingredient(
                        ingredient.item.identity_category if ingredient.item else None,
                        ingredient.item.display_name if ingredient.item else ingredient.raw_name,
                        ingredient.quantity,
                    )
                    for ingredient in recipe.ingredients
                ),
            )
        if actual is None or expected is None:
            fields = ["missing_local" if actual is None else "missing_reference"]
        else:
            fields = [
                field
                for field in ("item_name", "profession", "required_level")
                if getattr(actual, field) != getattr(expected, field)
            ]
            if Counter(actual.ingredients) != Counter(expected.ingredients):
                fields.append("ingredients")
        if fields:
            differences.append(
                {
                    "item_id": int(identity.split(":")[1]),
                    "fields": fields,
                    "local": asdict(actual) if actual else None,
                    "reference": asdict(expected) if expected else None,
                }
            )
        else:
            matches += 1
    return {
        "source": TECKIUM_DATA,
        "reference_checksum": checksum,
        "audited_at": datetime.now(UTC).isoformat(),
        "local_releases": sorted(
            {recipe.source_record.import_batch.filename for recipe in local.values()}
        ),
        "matches": matches,
        "differences": differences,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit Tal Kasha recipes against Teckium Dofus 3")
    parser.add_argument("--source-directory", type=Path, help="Use saved Teckium job JSON files")
    parser.add_argument("--item-id", type=int, action="append", default=[])
    parser.add_argument(
        "--pinned-release", type=Path, help="Compare against a pinned Dofus release"
    )
    parser.add_argument("--previous-release", type=Path, help="Diff old and new pinned releases")
    parser.add_argument(
        "--verify", action="store_true", help="Record verification after an exact match"
    )
    args = parser.parse_args(argv)
    if (args.verify or args.previous_release) and not args.pinned_release:
        parser.error("--verify and --previous-release require --pinned-release")
    if args.pinned_release and (args.source_directory or args.item_id):
        parser.error("Pinned release verification covers every recipe")
    if args.previous_release:
        if args.verify:
            parser.error("A release-to-release diff cannot verify a hosted database")
        old = load_dofus_release(args.previous_release)
        new = load_dofus_release(args.pinned_release)
        changes = recipe_differences(release_recipes(old), release_recipes(new))
        for change in changes:
            change["previous"] = change.pop("hosted")
        print(
            json.dumps(
                {
                    "previous_version": old.version,
                    "dataset_version": new.version,
                    "differences": changes,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    settings = Settings.from_env()
    validate_world_paths(settings)
    database_path = world_settings(settings, WORLDS[1]).database_path
    if not database_path.is_file():
        parser.error(f"Tal Kasha database does not exist: {database_path}")
    url = URL.create(
        "sqlite",
        database=database_path.resolve().as_uri(),
        query={"mode": "rw" if args.verify else "ro", "uri": "true"},
    )
    engine = create_engine(url)
    try:
        with Session(engine) as session:
            if args.pinned_release:
                report = audit_pinned_recipes(
                    session, load_dofus_release(args.pinned_release), verify=args.verify
                )
            else:
                report = audit_recipes(session, args.source_directory, args.item_id)
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(2, f"Recipe audit failed: {error}\n")
    finally:
        engine.dispose()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(report["differences"]))
