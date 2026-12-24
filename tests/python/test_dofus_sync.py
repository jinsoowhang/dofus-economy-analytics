import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from dofus_touch_economy.database import Base, create_engine_for_url, create_session_factory
from dofus_touch_economy.dofus_sync import (
    BENCHMARK_SOURCE,
    seed_touch_benchmarks,
    sync_dofus_release,
)
from dofus_touch_economy.models import (
    ImportBatch,
    Item,
    PriceObservation,
    Recipe,
    SaleListing,
    SourceRecord,
)
from dofus_touch_economy.recipe_audit import audit_recipes
from dofus_touch_economy.schemas import ItemCreate, PriceObservationCreate, SaleListingCreate
from dofus_touch_economy.services.catalog import CatalogItemConflict, CatalogService
from dofus_touch_economy.services.pricing import PriceService
from dofus_touch_economy.services.recipes import RecipeCalculatorService, RecipeCatalogService
from dofus_touch_economy.services.sales import SalesService


@pytest.fixture
def pc_release(tmp_path):
    directory = tmp_path / "release"
    directory.mkdir()

    def unity(class_name, rows):
        return {
            "references": {"RefIds": [{"type": {"class": class_name}, "data": row} for row in rows]}
        }

    payloads = {
        "release.json": {"tag_name": "3.0.0.0"},
        "MAPPED_ITEMS.json": [
            {
                "ankama_id": item_id,
                "name": {"en": name},
                "type": {
                    "categoryId": 2 if item_id == 1 else 0,
                    "name": {"en": "Ore" if item_id == 1 else "Ring"},
                },
                "pods": 2,
                "iconId": item_id,
            }
            for item_id, name in [
                (1, "Synthetic Ore"),
                (2, "Synthetic Ring"),
                (3, "Synthetic Ring"),
            ]
        ],
        "recipes.json": unity(
            "RecipeData",
            [
                {
                    "resultId": 2,
                    "ingredientIds": {"Array": [1]},
                    "quantities": {"Array": [3]},
                    "jobId": 1,
                    "resultLevel": 150,
                }
            ],
        ),
        "jobs.json": unity("JobData", [{"id": 1, "nameId": 42}]),
        "en.json": {"entries": {"42": "Jeweller"}},
    }
    for name, data in payloads.items():
        (directory / name).write_text(json.dumps(data))
    return directory


def test_pc_import_uses_ids_and_own_recipes_preserves_history_and_is_idempotent(
    session_factory, pc_release
):
    first = sync_dofus_release(session_factory, pc_release)
    assert (first.item_count, first.recipe_count, first.created_batch) == (3, 1, True)
    assert sync_dofus_release(session_factory, pc_release).created_batch is False
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Item)) == 3
        rings = list(session.scalars(select(Item).where(Item.display_name == "Synthetic Ring")))
        assert len({item.uuid for item in rings}) == 2
        recipe = session.scalar(select(Recipe))
        assert recipe.crafted_item.identity_category == "dofus:2"
        assert recipe.ingredients[0].item.identity_category == "dofus:1"
        assert recipe.ingredients[0].quantity == 3
        detail = CatalogService(session, "Tal Kasha").detail(recipe.crafted_item.uuid)
        assert detail.recipe.profession == "Jeweller"
        assert detail.recipe.profession_level == 150
        assert detail.recipe.source == "Dofusdude Dofus 3 main"
        assert detail.recipe.source_version == "3.0.0.0"
        assert (
            detail.recipe.last_verified_date
            == recipe.source_record.import_batch.completed_at.date()
        )
        rows = RecipeCatalogService(session, "Tal Kasha").browse()
        assert rows.rows[0].profession_level == 150
        with pytest.raises(CatalogItemConflict):
            CatalogService(session, "Tal Kasha").create_manual(
                ItemCreate(display_name="Synthetic Ring", category="Ring")
            )
        original_uuid = recipe.crafted_item.uuid
        PriceService(session, "Tal Kasha").record(
            original_uuid,
            PriceObservationCreate(lot_quantity=1, total_price=900, observed_at=datetime.now(UTC)),
        )
    path = pc_release / "recipes.json"
    changed = json.loads(path.read_text())
    changed["references"]["RefIds"][0]["data"]["quantities"]["Array"] = [4]
    path.write_text(json.dumps(changed))
    assert sync_dofus_release(session_factory, pc_release).created_batch is True
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Recipe)) == 2
        assert (
            session.scalar(select(Item.uuid).where(Item.identity_category == "dofus:2"))
            == original_uuid
        )
        assert (
            CatalogService(session, "Tal Kasha").detail(original_uuid).current_price.total_price
            == 900
        )
        assert session.scalar(select(SaleListing)) is None


def test_invalid_recipe_aborts_before_any_catalog_writes(session_factory, pc_release):
    path = pc_release / "recipes.json"
    data = json.loads(path.read_text())
    data["references"]["RefIds"][0]["data"]["quantities"]["Array"] = [-1]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="quantity"):
        sync_dofus_release(session_factory, pc_release)
    with session_factory() as session:
        assert session.scalar(select(ImportBatch)) is None
        assert session.scalar(select(Item)) is None


def test_benchmarks_are_labeled_idempotent_and_never_override_pc_observations(
    session_factory, catalog_item, pc_release, tmp_path
):
    pc_engine = create_engine_for_url(f"sqlite+pysqlite:///{tmp_path / 'pc.sqlite3'}")
    Base.metadata.create_all(pc_engine)
    pc_factory = create_session_factory(pc_engine)
    try:
        sync_dofus_release(pc_factory, pc_release)
        with session_factory() as session:
            PriceService(session, "Dodge").record(
                catalog_item.uuid,
                PriceObservationCreate(
                    lot_quantity=10,
                    total_price=300,
                    observed_at=datetime.now(UTC) - timedelta(days=1),
                ),
            )
        assert seed_touch_benchmarks(session_factory, pc_factory, "Dodge") == 1
        assert seed_touch_benchmarks(session_factory, pc_factory, "Dodge") == 0
        with pc_factory() as session:
            item = session.scalar(select(Item).where(Item.identity_category == "dofus:1"))
            benchmark = PriceService(session, "Tal Kasha").current_for_item(
                item.id, include_estimates=True
            )
            assert benchmark.source == BENCHMARK_SOURCE
            assert benchmark.unit_price == 30
            assert benchmark.lot_quantity == 10
            PriceService(session, "Tal Kasha").record(
                item.uuid,
                PriceObservationCreate(
                    lot_quantity=1, total_price=45, observed_at=datetime.now(UTC)
                ),
            )
            assert PriceService(session, "Tal Kasha").current_for_item(item.id).source == "manual"
        assert seed_touch_benchmarks(session_factory, pc_factory, "Dodge") == 0
        with session_factory() as session:
            assert session.scalar(select(func.count()).select_from(PriceObservation)) == 1
    finally:
        pc_engine.dispose()


def test_pc_recipes_ignore_foreign_rows_and_retire_removed_recipes(session_factory, pc_release):
    sync_dofus_release(session_factory, pc_release)
    with session_factory() as session:
        recipe = session.scalar(select(Recipe))
        item_uuid = recipe.crafted_item.uuid
        session.add(
            Recipe(
                crafted_item=recipe.crafted_item,
                profession="Touch profession",
                source_record=SourceRecord(
                    import_batch=ImportBatch(
                        dataset="dofus_touch_live_recipes",
                        filename="touch.json",
                        checksum="foreign",
                        status="completed",
                    ),
                    row_number=1,
                    raw_payload_json="{}",
                    status="accepted",
                    validation_messages_json="[]",
                ),
            )
        )
        session.commit()
        assert CatalogService(session, "Tal Kasha").detail(item_uuid).recipe.profession_level == 150
        assert RecipeCatalogService(session, "Tal Kasha").browse().rows[0].profession_level == 150

    (pc_release / "recipes.json").write_text('{"references":{"RefIds":[]}}')
    sync_dofus_release(session_factory, pc_release)
    with session_factory() as session:
        assert CatalogService(session, "Tal Kasha").detail(item_uuid).recipe is None
        assert not RecipeCatalogService(session, "Tal Kasha").browse().rows
        assert session.scalar(select(func.count()).select_from(Recipe)) == 2


def test_teckium_audit_compares_recipe_levels_ingredient_names_and_quantities(
    session_factory, pc_release, tmp_path
):
    sync_dofus_release(session_factory, pc_release)
    (tmp_path / "metiers.json").write_text(
        json.dumps([{"id": 1, "nom": "Jeweller", "recettes": 1}])
    )
    path = tmp_path / "1.json"
    source = {
        "r": [[2, "Synthetic Ring", 150, "", 100, "Ring", [[1, 3]]]],
        "i": {"1": ["Synthetic Ore", ""]},
    }
    path.write_text(json.dumps(source))
    with session_factory() as session:
        assert audit_recipes(session, tmp_path)["matches"] == 1
        source["r"][0][2] = 151
        source["r"][0][6][0][1] = 4
        source["i"]["1"][0] = "Other Synthetic Ore"
        path.write_text(json.dumps(source))
        report = audit_recipes(session, tmp_path, [2])
        assert report["matches"] == 0
        difference = report["differences"][0]
        assert difference["fields"] == ["required_level", "ingredients"]
        assert difference["local"]["required_level"] == 150
        assert difference["reference"]["ingredients"] == (
            {"item_identity": "dofus:1", "name": "Other Synthetic Ore", "quantity": 4},
        )


def test_pc_estimates_stay_out_of_craft_and_listing_profit(session_factory, pc_release):
    sync_dofus_release(session_factory, pc_release)
    with session_factory() as session:
        ore = session.scalar(select(Item).where(Item.identity_category == "dofus:1"))
        ring = session.scalar(select(Item).where(Item.identity_category == "dofus:2"))
        PriceService(session, "Tal Kasha").record(
            ore.uuid,
            PriceObservationCreate(
                lot_quantity=1,
                total_price=25,
                source="game_average",
                observed_at=datetime.now(UTC),
            ),
        )
        session.add(
            PriceObservation(
                item=ore,
                lot_quantity=1,
                total_price=505,
                market_context="Tal Kasha",
                source="imported",
                observed_at=datetime.now(UTC),
            )
        )
        session.commit()
        with session_factory(info={"owner_id": "another-user"}) as peer_session:
            peer_session.add(
                PriceObservation(
                    item_id=ore.id,
                    lot_quantity=1,
                    total_price=450,
                    market_context="Tal Kasha",
                    source="manual",
                    observed_at=datetime.now(UTC),
                )
            )
            peer_session.commit()
        catalog = CatalogService(session, "Tal Kasha")
        recipes = RecipeCatalogService(session, "Tal Kasha")
        assert not recipes.ingredient_price_review(
            profession="Jeweller", minimum_level=1, maximum_level=149
        )[0]
        assert recipes.ingredient_price_review(
            profession="Jeweller", minimum_level=150, maximum_level=150
        )[0] == [(ore, 3)]
        assert not recipes.ingredient_price_review(
            profession="Shoemaker", minimum_level=1, maximum_level=200
        )[0]
        detail = catalog.detail(ring.uuid)
        assert detail.recipe.ingredients[0].price_status == "Estimated price"
        assert not detail.metrics.is_complete
        calculator = RecipeCalculatorService(session, "Tal Kasha").calculate({ring.uuid: 1})
        assert calculator.total_cost is None
        assert calculator.ingredients[0].price_status == "Estimated price"

        sales = SalesService(session, "Tal Kasha")
        listing = sales.start(SaleListingCreate(item_uuid=ring.uuid, asking_price=1234))
        assert listing.recipe_cost_status == "Estimated prices excluded"
        assert listing.recipe_cost is None and listing.profit is None
        assert sales.mark_sold(listing.uuid).recipe_cost is None

        PriceService(session, "Tal Kasha").record(
            ore.uuid,
            PriceObservationCreate(lot_quantity=1, total_price=40, observed_at=datetime.now(UTC)),
        )
        assert not recipes.ingredient_price_review(
            profession="Jeweller", minimum_level=150, maximum_level=150
        )[0]
        assert catalog.detail(ring.uuid).metrics.recipe_cost == 120


def test_pinned_recipe_audit_blocks_changed_rows_and_preserves_prices(tmp_path, pc_release):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    from dofus_touch_economy.dofus_sync import load_dofus_release
    from dofus_touch_economy.pinned_recipe_audit import audit_pinned_recipes

    engine = create_engine_for_url(f"sqlite:///{tmp_path / 'verification.sqlite3'}")
    config = Config("alembic.ini")
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    factory = create_session_factory(engine)
    sync_dofus_release(factory, pc_release)
    release = load_dofus_release(pc_release)
    with factory() as session:
        recipe = session.scalar(select(Recipe))
        ring_uuid = recipe.crafted_item.uuid
        ore_uuid = recipe.ingredients[0].item.uuid
        PriceService(session, "Tal Kasha").record(
            ore_uuid,
            PriceObservationCreate(lot_quantity=1, total_price=42, observed_at=datetime.now(UTC)),
        )
        assert audit_pinned_recipes(session, release)["differences"] == []
    with engine.begin() as connection:
        connection.execute(text("UPDATE recipe_ingredients SET quantity = 19, raw_name = 'Fake'"))
        connection.execute(
            text(
                "UPDATE items SET display_name = 'Wrong label' WHERE identity_category = 'dofus:1'"
            )
        )
    with factory() as session:
        audit = audit_pinned_recipes(session, release, verify=True)
        assert not audit["verified"]
        difference = audit["differences"][0]
        assert difference["field"] == "ingredients"
        assert difference["hosted"][0]["display_name"] == "Wrong label"
        assert difference["hosted"][0]["source_name"] == "Fake"
        assert difference["dataset"][0]["quantity"] == 3
        assert session.scalar(select(Recipe.verified_at)) is None
        detail = CatalogService(session, "Tal Kasha").detail(ring_uuid)
        assert detail.recipe.is_verified is False
        assert not detail.recipe.ingredients and detail.metrics is None
        assert not RecipeCatalogService(session, "Tal Kasha").browse().rows
        assert CatalogService(session, "Tal Kasha").detail(ore_uuid).current_price.unit_price == 42
    engine.dispose()


def test_pinned_3849_regression_fingerprints():
    import hashlib
    from dataclasses import asdict
    from pathlib import Path

    from dofus_touch_economy.dofus_sync import load_dofus_release
    from dofus_touch_economy.pinned_recipe_audit import release_recipes

    directory = Path("data/raw/dofus_pc/3.8.4.9")
    if not directory.is_dir():
        pytest.skip("The pinned release assets are kept outside Git")
    expected = {
        # Chafeerce Belt
        "2809": "d7139ff27f5426efc0561b0dae54c18f15f778137051b26a89909d2a121518da",
        # Gobball Breeder Boots
        "6470": "30e2ec3cca85a42509d4bfadc2c397d0d6b69576add23aada437112df9ba724b",
        # Ab'ho Ring
        "7123": "5f6f1ea4f2a9e56d08220e981c3956cafbf04714cdca416585ec6da22ce0baf2",
        # Feudala Geta
        "7244": "ecf4627863d926e18e6567b17ea21191c4c3795a33dbe651dd069be6ce87e44f",
        # Koalak Belt
        "8008": "b5322dc4a48d7dc88ef9b696527619bc7c31392a068f8dcad0ba76fb049473d0",
        # Coral Ring
        "8860": "0fb829e416f74c4a4a9375a1380a8466589a3e64c06ca2b02d938ead94164eb5",
        # Pippin Bloopts
        "9159": "6391df56d4903b9572e0223a4fd1b58dd068cb7eb6df92cd6aa85a3ed8c1e7e6",
    }
    recipes = release_recipes(load_dofus_release(directory))
    for item_id, fingerprint in expected.items():
        payload = json.dumps(asdict(recipes[f"dofus:{item_id}"]), sort_keys=True)
        assert hashlib.sha256(payload.encode()).hexdigest() == fingerprint
