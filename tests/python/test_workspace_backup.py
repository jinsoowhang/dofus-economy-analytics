import csv
import io
import json
import re
import sqlite3
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zipfile import ZipFile

import pytest
from sqlalchemy import func, select

from dofus_touch_economy.models import (
    CraftingPlan,
    ImportBatch,
    Item,
    PriceObservation,
    Recipe,
    RecipeIngredient,
    SaleListing,
    SourceRecord,
    utc_now,
)
from dofus_touch_economy.repositories.prices import PriceRepository
from dofus_touch_economy.services.backup_storage import (
    BackupStorage,
    before_deploy,
    take_daily_backups,
)
from dofus_touch_economy.services.workspace_backup import WorkspaceBackupService, read_backup
from dofus_touch_economy.worlds import WORLDS, world_settings

WORLD = WORLDS[1]
BASE = "/settings/backups"
MARKET = "Tal Kasha"


def world_path(path):
    return f"{BASE}{path}?world={WORLD.key}"


def create_price(item, price, day, *, market=MARKET):
    return PriceObservation(
        item_id=item.id,
        market_context=market,
        lot_quantity=1,
        total_price=price,
        source="manual",
        observed_at=day,
        observed_by_contributor=True,
    )


@pytest.fixture
def workspace(app):
    factory = app.state.world_session_factories[WORLD.key]
    from dofus_touch_economy.database import Base

    Base.metadata.create_all(factory.kw["bind"])
    observed = datetime(2026, 12, 20, tzinfo=UTC)
    with factory() as session:
        ore = Item(
            display_name="Synthetic ore", normalized_name="synthetic ore", identity_category="ore"
        )
        ring = Item(
            display_name="Synthetic ring",
            normalized_name="synthetic ring",
            identity_category="ring",
        )
        batch = ImportBatch(dataset="test", filename="synthetic", checksum="a", status="completed")
        source = SourceRecord(
            import_batch=batch, row_number=1, raw_payload_json="{}", status="valid"
        )
        session.add_all([ore, ring, source])
        session.flush()
        recipe = Recipe(
            crafted_item_id=ring.id,
            profession="Jeweller",
            source_record_id=source.id,
        )
        session.add(recipe)
        session.flush()
        session.add(
            RecipeIngredient(
                recipe_id=recipe.id,
                item_id=ore.id,
                raw_name="Synthetic ore",
                normalized_name="synthetic ore",
                quantity=2,
                position=1,
            )
        )
        price = create_price(ore, 100, observed)
        sold_price = create_price(ring, 700, observed)
        sold_price.source = "sale_completed"
        session.add_all([price, sold_price])
        session.flush()
        session.add_all(
            [
                SaleListing(
                    item_id=ring.id, lot_quantity=1, asking_price=800, selling_started_at=observed
                ),
                SaleListing(
                    item_id=ring.id,
                    lot_quantity=1,
                    asking_price=700,
                    price_observation_id=sold_price.id,
                    selling_started_at=observed,
                    date_sold=observed + timedelta(days=1),
                    recipe_cost_at_sale=200,
                ),
                CraftingPlan(
                    profession="Jeweller",
                    status="bought",
                    plan_json=json.dumps(
                        {
                            "profession": "Jeweller",
                            "version": "synthetic",
                            "steps": [],
                            "warnings": [],
                            "shopping_list": "Synthetic ore\n×2",
                            "missing_prices": [],
                            "leftover": [],
                            "known_ingredient_cost": "200",
                            "total_ingredient_cost": "200",
                            "budget_remaining": "500",
                            "xp_gained": 0,
                            "end_level": 40,
                            "target_reached": None,
                        }
                    ),
                ),
            ]
        )
        session.commit()
    with factory(info={"owner_id": "other"}) as session:
        session.add_all(
            [
                create_price(ore, 200, observed - timedelta(days=1)),
                SaleListing(
                    item_id=ring.id, lot_quantity=1, asking_price=9000, selling_started_at=observed
                ),
            ]
        )
        session.commit()
    return factory, ore, observed


def _csv(archive: ZipFile, table: str):
    return list(csv.DictReader(io.StringIO(archive.read(f"{table}.csv").decode())))


def _preview(client, body, *, allow_old=False, world=WORLD.key):
    return client.post(
        f"{BASE}/preview?world={world}",
        files={"backup_file": ("previous.zip", body, "application/zip")},
        data={"replace_prices": str(allow_old).lower()},
    )


def _restore_key(response):
    assert response.status_code == 200, response.text
    return re.search(r'name="key" value="([^"]+)"', response.text).group(1)


@pytest.mark.parametrize("world", WORLDS, ids=lambda world: world.key)
def test_backups_is_active_in_data_navigation(client, world):
    path = f"{BASE}?world={world.key}"
    response = client.get(path)
    assert response.status_code == 200
    assert re.search(r'<summary class="site-tab is-active">\s*<span>Data</span>', response.text)
    data_menu = response.text.split('aria-label="Data navigation">', 1)[1].split("</div>", 1)[0]
    assert f'href="{path}" class="site-submenu-link is-active" aria-current="page"' in data_menu
    assert response.text.count(f'href="{path}"') == 1


def test_export_reconciles_csv_and_previews_no_changes(client, workspace):
    export = client.get(world_path("/export"))
    assert export.status_code == 200
    assert "dofus-tal-kasha-export-" in export.headers["content-disposition"]
    with ZipFile(io.BytesIO(export.content)) as archive:
        assert archive.testzip() is None
        assert [row["price"] for row in _csv(archive, "prices")] == ["100"]
        assert [row["price_each"] for row in _csv(archive, "listings")] == ["800"]
        assert [row["price_each"] for row in _csv(archive, "sales")] == ["700"]
        assert [row["shopping_list"] for row in _csv(archive, "plans")] == ["Synthetic ore\n×2"]
        for table in ("prices", "listings", "sales", "plans"):
            assert client.get(world_path(f"/csv/{table}")).content == archive.read(f"{table}.csv")
        assert set(json.loads(archive.read("backup.json"))) == {
            "version",
            "workspace",
            "exported_at",
            "items",
            "prices",
            "listings",
            "plans",
        }
    preview = _preview(client, export.content)
    assert preview.status_code == 200
    assert "No changes to apply" in preview.text
    assert "Confirm restore" not in preview.text
    wrong_world = _preview(client, export.content, world=WORLDS[0].key)
    assert wrong_world.status_code == 422
    assert "different workspace" in wrong_world.text
    blair = client.get(f"{BASE}/export?world={WORLDS[0].key}")
    parsed = read_backup(blair.content, WORLDS[0].key)
    assert not parsed.listings and not parsed.prices


def test_older_price_needs_opt_in_and_append_is_idempotent(client, workspace):
    factory, ore, observed = workspace
    archive = client.get(world_path("/export")).content
    with factory() as session:
        session.add(create_price(ore, 525, observed + timedelta(days=2)))
        session.commit()

    protected = _preview(client, archive)
    assert "Keep the newer manual price" in protected.text
    assert "No changes to apply" in protected.text
    key = _restore_key(_preview(client, archive, allow_old=True))
    response = client.post(world_path("/restore"), data={"key": key}, follow_redirects=False)
    assert response.status_code == 303
    assert "restored=1" in response.headers["location"]
    assert "No changes to apply" in _preview(client, archive, allow_old=True).text
    repeated = client.post(world_path("/restore"), data={"key": key}, follow_redirects=False)
    assert "restored=0" in repeated.headers["location"]
    with factory() as session:
        assert PriceRepository(session).latest_valid(ore.id, MARKET).total_price == 100
        assert set(
            session.scalars(
                select(PriceObservation.total_price).where(
                    PriceObservation.item_id == ore.id, PriceObservation.contributor_id == "owner"
                )
            )
        ) == {100, 525}
        assert (
            session.scalar(
                select(func.count())
                .select_from(PriceObservation)
                .where(
                    PriceObservation.item_id == ore.id, PriceObservation.contributor_id == "owner"
                )
            )
            == 3
        )


def test_restore_rechecks_preview_and_recovers_missing_rows(client, workspace):
    factory, _, _ = workspace
    content = client.get(world_path("/export")).content
    with factory() as session:
        plan = session.scalar(select(CraftingPlan))
        plan.status = "listed"
        session.delete(
            session.scalar(select(SaleListing).where(SaleListing.date_sold.is_not(None)))
        )
        session.commit()
    preview = _preview(client, content)
    key = _restore_key(preview)
    assert "Replace listed plan with bought plan" in preview.text
    with factory() as session:
        session.scalar(select(CraftingPlan)).status = "crafted"
        session.commit()
    stale = client.post(world_path("/restore"), data={"key": key})
    assert stale.status_code == 422
    assert "Data changed after preview" in stale.text
    key = _restore_key(_preview(client, content))
    restored = client.post(world_path("/restore"), data={"key": key})
    assert "2 rows restored" in restored.text
    with factory() as session:
        sale = session.scalar(select(SaleListing).where(SaleListing.date_sold.is_not(None)))
        assert sale.asking_price == sale.price_observation.total_price == 700
        assert sale.recipe_cost_at_sale == 200
        assert session.scalar(select(CraftingPlan)).status == "bought"
    assert "No changes to apply" in _preview(client, content).text


def test_daily_exports_are_distinct_downloadable_and_expire(client, app, workspace):
    factory, ore, observed = workspace
    settings = app.state.settings
    scoped = world_settings(settings, WORLD)
    now = utc_now()
    owner = BackupStorage(scoped, WORLD, "owner")
    other = BackupStorage(scoped, WORLD, "other")
    expired = owner.snapshot((now - timedelta(days=30)).date())
    expired.parent.mkdir(parents=True)
    expired.write_bytes(b"expired")
    with factory(info={"owner_id": "other"}) as session:
        other.save_snapshot(WorkspaceBackupService(session, WORLD.key, WORLD.server, MARKET), now)
    take_daily_backups(settings, app.state.world_session_factories, now)
    assert not expired.exists()
    other_archive = read_backup(other.snapshot(now.date()).read_bytes(), WORLD.key)
    assert [price.total_price for price in other_archive.prices] == [200]
    daily = client.get(world_path(f"/daily/{now.date()}"))
    assert daily.status_code == 200
    assert "No changes to apply" in _preview(client, daily.content).text
    with factory() as session:
        session.add(create_price(ore, 300, observed + timedelta(days=3)))
        session.commit()
    take_daily_backups(settings, app.state.world_session_factories, now)
    assert owner.snapshot(now.date()).read_bytes() == daily.content
    assert "Keep the newer manual price" in _preview(client, daily.content).text
    assert client.get(world_path(f"/daily/{expired.stem}")).status_code == 404

    before_deploy(settings)
    copies = sorted((scoped.database_path.parent / "backups" / "before-deploy").glob("*.sqlite3"))
    assert len(copies) == 2
    for copy in copies:
        with sqlite3.connect(copy) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)


def test_restore_preview_key_is_account_and_world_scoped(app, workspace):
    scoped = world_settings(app.state.settings, WORLD)
    owner = BackupStorage(scoped, WORLD, "owner")
    now = utc_now()
    factory, _, _ = workspace
    with factory() as session:
        service = WorkspaceBackupService(session, WORLD.key, WORLD.server, MARKET)
        backup = service.export(now).backup
    key = owner.stage(backup, "fingerprint", False)
    assert owner.staged(key, now + timedelta(seconds=1))[0] == backup
    for store in (
        BackupStorage(scoped, WORLD, uuid4().hex),
        BackupStorage(app.state.settings, WORLDS[0], "owner"),
    ):
        with pytest.raises(ValueError, match="expired or is unavailable"):
            store.staged(key, now)
