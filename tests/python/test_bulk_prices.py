import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from dofus_touch_economy.importers.service import ImportService
from dofus_touch_economy.models import Item, PriceObservation
from dofus_touch_economy.schemas import PriceObservationCreate
from dofus_touch_economy.services.pricing import PriceService


def test_bulk_price_preview_and_stale_confirmation(client, session_factory, catalog_item):
    path = "/missing-prices/entry"
    form = {"prices": "(Synthetic Ore ×4) - 1,234", "world": "touch-blair"}
    preview = client.post(path, data=form)
    assert preview.status_code == 200
    assert "Review price changes" in preview.text and "1,234" in preview.text
    token = re.search(r'name="preview_token" value="([^"]+)"', preview.text)[1]

    with session_factory() as session:
        assert session.scalar(select(PriceObservation)) is None
        PriceService(session, "Dodge").record(
            catalog_item.uuid,
            PriceObservationCreate(lot_quantity=1, total_price=77, observed_at=datetime.now(UTC)),
        )

    conflict = client.post(path, data={**form, "preview_token": token})
    assert conflict.status_code == 422
    assert "Preview the batch again" in conflict.text
    preview = client.post(path, data=form)
    token = re.search(r'name="preview_token" value="([^"]+)"', preview.text)[1]
    saved = client.post(path, data={**form, "preview_token": token}, follow_redirects=False)
    assert saved.status_code == 303
    with session_factory() as session:
        rows = session.scalars(select(PriceObservation).order_by(PriceObservation.id)).all()
        assert [(row.total_price, row.source, row.market_context) for row in rows] == [
            (77, "manual", "Dodge"),
            (1234, "manual", "Dodge"),
        ]


def test_invalid_bulk_batch_saves_nothing(client, session_factory, catalog_item):
    response = client.post(
        "/missing-prices/entry",
        data={"prices": "Synthetic Ore - 1234\nUnknown Item - 333", "world": "touch-blair"},
    )
    assert response.status_code == 422
    assert "unknown item" in response.text
    with session_factory() as session:
        assert session.scalar(select(PriceObservation)) is None


def test_missing_prices_shows_stale_and_estimated_ingredients(client, session_factory, fixture_dir):
    ImportService(session_factory, market_context="Dodge").import_files(
        fixture_dir / "item_cost_valid.csv", fixture_dir / "item_recipes_valid.csv"
    )
    with session_factory() as session:
        for observation in session.scalars(select(PriceObservation)):
            observation.invalidated_at = datetime.now(UTC)
            observation.invalidation_reason = "Price quality fixture"
        session.commit()
        items = {item.normalized_name: item.uuid for item in session.scalars(select(Item))}
        service = PriceService(session, "Dodge")
        service.record(
            items["synthetic ore"],
            PriceObservationCreate(
                lot_quantity=1, total_price=1234, observed_at=datetime.now(UTC) - timedelta(days=15)
            ),
        )
        service.record(
            items["synthetic fiber"],
            PriceObservationCreate(
                lot_quantity=1,
                total_price=4321,
                source="game_average",
                observed_at=datetime.now(UTC),
            ),
        )
    page = client.get("/missing-prices")
    assert page.status_code == 200
    assert "Ingredient price status" in page.text
    assert "Stale price" in page.text
    assert "Estimated price (excluded)" in page.text
    assert "Game average" in page.text
    item = client.get(f"/items/{items['synthetic widget']}")
    assert "Stale price (more than 14 days old)" in item.text
    assert "Estimated price (excluded)" in item.text
