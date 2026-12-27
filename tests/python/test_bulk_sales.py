from datetime import UTC, datetime, timedelta
from html import unescape
from re import search

import pytest
from sqlalchemy import func, select

from dofus_touch_economy.database import Base, create_engine_for_url, create_session_factory
from dofus_touch_economy.models import (
    ImportBatch,
    Item,
    PriceObservation,
    Recipe,
    RecipeIngredient,
    SaleListing,
    SalesBulkOperation,
    SourceRecord,
)
from dofus_touch_economy.normalization import normalize_item_name
from dofus_touch_economy.services.bulk_sales import BulkSales, parse_sales_batch
from dofus_touch_economy.services.sales import SaleListingConflict
from dofus_touch_economy.worlds import WORLDS, world_settings

WORLD = "dofus-tal-kasha"


@pytest.fixture
def tal_kasha(app):
    engine = create_engine_for_url(world_settings(app.state.settings, WORLDS[1]).database_url)
    Base.metadata.create_all(engine)
    yield create_session_factory(engine)
    engine.dispose()


def item(session, name, identity):
    row = Item(
        display_name=name, normalized_name=normalize_item_name(name), identity_category=identity
    )
    session.add(row)
    session.flush()
    return row


def listing(session, asset, price, *, sold=False, day=3):
    now = datetime.now(UTC)
    row = SaleListing(
        item_id=asset.id,
        asking_price=price,
        lot_quantity=1,
        selling_started_at=now - timedelta(days=day),
        date_sold=now - timedelta(days=1) if sold else None,
    )
    session.add(row)
    session.flush()
    return row


def confirmation(markup):
    return {
        "world": WORLD,
        "batch_json": unescape(search(r'name="batch_json" value="([^"]+)"', markup)[1]),
        "preview_token": search(r'name="preview_token" value="([^"]+)"', markup)[1],
    }


def test_pasted_sales_match_exact_price_report_skips_and_undo_restores_rows(client, tal_kasha):
    with tal_kasha() as session:
        koalak = item(session, "Koalak Belt", "dofus:1")
        gadjet = item(session, "Gadjet's Belt", "dofus:2")
        coral = item(session, "Coral Ring", "dofus:3")
        matches = [listing(session, koalak, 67000, day=day) for day in (4, 3, 2)]
        matches.extend([listing(session, gadjet, 3400), listing(session, coral, 5400)])
        remaining = [listing(session, koalak, 69000), listing(session, koalak, 67000, day=1)]
        ids = {row.uuid for row in matches}
        others = {row.uuid for row in remaining}
        before = {
            row.uuid: (row.asking_price, row.selling_started_at.replace(tzinfo=None))
            for row in matches
        }
        session.commit()

    path = "/sales/operations"
    preview = client.post(
        f"{path}/preview",
        data={
            "world": WORLD,
            "kind": "sell",
            "pasted": "Koalak Belt ×3 @ 67,000\nGadjet's Belt - 1 - 3400\n"
            "Coral Ring ×1 @ 5,400\nOther Belt ×1 @ 2,000\nKoalak Belt ×2 @ 67,000",
        },
    )
    assert preview.status_code == 200
    assert "Not found" in preview.text and "Quantity exceeds active" in preview.text
    with tal_kasha() as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(SaleListing)
                .where(SaleListing.date_sold.is_not(None))
            )
            == 0
        )
    fields = confirmation(preview.text)
    applied = client.post(f"{path}/confirm", data=fields, follow_redirects=False)
    assert applied.status_code == 303
    assert client.post(f"{path}/confirm", data=fields).status_code == 422

    with tal_kasha() as session:
        assert (
            set(session.scalars(select(SaleListing.uuid).where(SaleListing.date_sold.is_not(None))))
            == ids
        )
        assert (
            set(session.scalars(select(SaleListing.uuid).where(SaleListing.date_sold.is_(None))))
            == others
        )
        operation_uuid = session.scalar(select(SalesBulkOperation.uuid))
    undone = client.post(f"{path}/{operation_uuid}/undo", data={"world": WORLD})
    assert "Bulk operation undone" in undone.text
    with tal_kasha() as session:
        restored = session.scalars(select(SaleListing).where(SaleListing.uuid.in_(ids))).all()
        assert all(row.date_sold is None for row in restored)
        assert {row.uuid: (row.asking_price, row.selling_started_at) for row in restored} == before
        prices = list(session.scalars(select(PriceObservation)))
        assert len(prices) == 5 and all(price.invalidated_at is not None for price in prices)
    assert client.get(f"{path}?world=touch-blair").status_code == 404


def test_listing_preview_shows_losses_cost_gaps_and_price_sanity(client, tal_kasha):
    with tal_kasha() as session:
        output = item(session, "Ab'ho Ring", "dofus:7123")
        component = item(session, "Synthetic Ore", "dofus:456")
        batch = ImportBatch(
            dataset="dofus_pc_release",
            filename="dofus3-test.json",
            checksum="fixture",
            status="completed",
            accepted_count=1,
            rejected_count=0,
            warning_count=0,
        )
        record = SourceRecord(
            import_batch=batch,
            row_number=1,
            raw_payload_json='{"requiredProfessionLevel":68}',
            status="accepted",
            validation_messages_json="[]",
        )
        recipe = Recipe(
            crafted_item_id=output.id,
            source_record=record,
            profession="Jeweller",
            verified_at=datetime.now(UTC),
        )
        recipe.ingredients.append(
            RecipeIngredient(
                position=1,
                item_id=component.id,
                quantity=3,
                raw_name=component.display_name,
                normalized_name=component.normalized_name,
            )
        )
        observed = PriceObservation(
            item_id=component.id,
            lot_quantity=1,
            total_price=8938,
            observed_at=datetime.now(UTC),
            market_context="Tal Kasha",
            source="manual",
        )
        session.add_all(
            [
                recipe,
                observed,
                *[
                    SaleListing(item_id=output.id, asking_price=9000, lot_quantity=1)
                    for _ in range(154)
                ],
            ]
        )
        listing(session, output, 50000, sold=True)
        session.commit()
        output_uuid = output.uuid
        observation_id = observed.id

    path = "/sales/operations"
    assert "154 active listings" in client.get(f"/sales?world={WORLD}").text
    for quantity in (30, 32, 33):
        batch = client.post(
            f"{path}/preview",
            data={"world": WORLD, "kind": "list", "pasted": f"Ab'ho Ring ×{quantity} @ 19000"},
        )
        assert f"<strong>{154 + quantity}</strong>" in batch.text
        assert "Confirm listings" in batch.text
    preview = client.post(
        "/sales",
        data={
            "world": WORLD,
            "item_uuid": str(output_uuid),
            "quantity": "2",
            "asking_price": "19,000",
        },
    )
    for text in (
        "26,814",
        "-7,814",
        "-15,628",
        "Below craft cost",
        "different price",
        "last sale at 50,000",
    ):
        assert text in preview.text
    old = confirmation(preview.text)
    with tal_kasha() as session:
        observation = session.get(PriceObservation, observation_id)
        observation.invalidated_at = datetime.now(UTC)
        observation.invalidation_reason = "Test invalidate"
        session.commit()

    changed = client.post(f"{path}/confirm", data=old)
    assert changed.status_code == 422
    assert "Missing ingredient prices" in changed.text and "Synthetic Ore" in changed.text
    assert "Below craft cost" not in changed.text
    receipt = client.post(
        f"{path}/confirm", data=confirmation(changed.text), follow_redirects=False
    )
    assert receipt.status_code == 303
    with tal_kasha() as session:
        assert BulkSales(session, "Tal Kasha").sales.active_count() == 156
        op_id = session.scalar(select(SalesBulkOperation.uuid))
    assert client.post(f"{path}/{op_id}/undo", data={"world": WORLD}).status_code == 200
    with tal_kasha() as session:
        assert BulkSales(session, "Tal Kasha").sales.active_count() == 154
        assert all(row.invalidated_at for row in session.scalars(select(PriceObservation)))


def test_undo_declines_if_a_created_listing_was_repriced(tal_kasha):
    with tal_kasha() as session:
        item(session, "Ring", "dofus:20")
        session.commit()
        service = BulkSales(session, "Tal Kasha")
        request = parse_sales_batch("Ring ×2 @ 123", "list")
        operation = service.confirm(request, service.preview(request).token)
        row = session.scalar(select(SaleListing).order_by(SaleListing.id).limit(1))
        row.asking_price = 200
        session.commit()
        with pytest.raises(SaleListingConflict, match="listing changed"):
            service.undo(operation.uuid)
        assert service.sales.active_count() == 2


def test_listing_creation_above_former_cap(client, tal_kasha):
    with tal_kasha() as session:
        asset = item(session, "Synthetic equipment", "dofus:999")
        session.add_all(
            SaleListing(item_id=asset.id, asking_price=1000, lot_quantity=1) for _ in range(174)
        )
        sold_uuid = listing(session, asset, 1000, sold=True).uuid
        session.commit()
        active_uuid = session.scalar(
            select(SaleListing.uuid).where(SaleListing.date_sold.is_(None)).limit(1)
        )

    path = "/sales/operations"
    preview = client.post(
        f"{path}/preview",
        data={"world": WORLD, "kind": "list", "pasted": "Synthetic equipment ×20 @ 1000"},
    )
    assert "<strong>194</strong>" in preview.text
    assert "Confirm listings" in preview.text
    result = client.post(f"{path}/confirm", data=confirmation(preview.text), follow_redirects=False)
    assert result.status_code == 303
    with tal_kasha() as session:
        service = BulkSales(session, "Tal Kasha").sales
        assert service.active_count() == 194
        service.duplicate(active_uuid)
        service.reopen(sold_uuid)
        assert service.active_count() == 196
