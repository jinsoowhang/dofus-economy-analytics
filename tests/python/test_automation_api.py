import re
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_workspace_backup import workspace as workspace_fixture

from dofus_touch_economy.app import create_app
from dofus_touch_economy.models import (
    AutomationAudit,
    AutomationToken,
    PriceObservation,
    UserAccount,
    utc_now,
)
from dofus_touch_economy.services import automation

API = automation.API_PREFIX
HOST = "https://localhost"
UI = "/settings/api-tokens?world=dofus-tal-kasha"
UI_AUTH = {
    "X-Forwarded-User": "synthetic-owner",
    "X-Forwarded-Email": "owner@example.test",
    "Origin": HOST,
}


@pytest.fixture
def hosted(app):
    workspace = workspace_fixture.__wrapped__(app)
    # Reuse both initialized synthetic databases while activating hosted auth.
    settings = replace(
        app.state.settings,
        accounts_enabled=True,
        owner_email="owner@example.test",
        public_origin=HOST,
    )
    hosted_app = create_app(settings, session_factory=app.state.session_factory)
    with app.state.session_factory() as session:
        session.add(
            UserAccount(
                id="owner",
                email=settings.owner_email,
                google_subject="synthetic-owner",
                is_admin=True,
                status="approved",
            )
        )
        session.commit()
    with TestClient(hosted_app, base_url=HOST) as client:
        yield client, workspace[0]


def issue_token(client, scopes):
    result = client.post(
        UI, headers=UI_AUTH, data={"name": "Synthetic automation", "scopes": scopes}
    )
    assert result.status_code == 200, result.text
    token = re.search(r"(tk_[0-9a-f]{32}\.[A-Za-z0-9_-]{43})", result.text)[1]
    token_id = UUID(token.split(".")[0].removeprefix("tk_"))
    assert token not in client.get(UI, headers=UI_AUTH).text
    return {"Authorization": f"Bearer {token}"}, token_id


def test_bearer_sales_preview_confirm_undo_and_audit(hosted):
    client, factory = hosted
    headers, token_id = issue_token(client, ["read", "write:sales"])
    sale = {"lines": [{"name": "Synthetic ring", "quantity": 1, "price": 800}]}
    assert client.get(f"{API}/listings", headers=UI_AUTH).status_code == 401
    assert client.get(UI, headers=headers).status_code == 401
    assert client.get(f"{API}/listings?world=touch-blair", headers=headers).status_code == 403
    assert (
        client.post(
            f"{API}/sales/bulk", headers=headers, json={**sale, "dry_run": False}
        ).status_code
        == 409
    )

    preview = client.post(f"{API}/sales/bulk", headers=headers, json={**sale, "dry_run": True})
    assert preview.status_code == 200, preview.text
    assert preview.json()["rows"][0]["status"] == "Matched"
    before = client.get(f"{API}/listings?status=active", headers=headers)
    assert len(before.json()["rows"]) == 1
    command = {**sale, "dry_run": False, "preview_id": preview.json()["preview_id"]}
    confirmed = client.post(f"{API}/sales/bulk", headers=headers, json=command)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["rows_changed"] == 1
    receipt = confirmed.json()["rows"][0]
    assert receipt["listing_uuid"] == before.json()["rows"][0]["uuid"]
    assert receipt["source"] == "sale_completed"
    assert receipt["confidence"] == 90
    assert receipt["protected"] is False and receipt["conflict"] is False
    assert client.get(f"{API}/listings?status=active", headers=headers).json()["rows"] == []
    assert client.post(f"{API}/sales/bulk", headers=headers, json=command).status_code == 409
    undo_id = confirmed.json()["undo_id"]
    undone = client.post(f"{API}/sales/{undo_id}/undo", headers=headers, json={})
    assert undone.status_code == 200, undone.text
    assert client.get(f"{API}/listings?status=active", headers=headers).json() == before.json()

    with factory() as session:
        observation = session.scalar(
            select(PriceObservation).where(
                PriceObservation.uuid == UUID(receipt["observation_uuid"])
            )
        )
        assert observation.source == "sale_completed" and observation.total_price == 800
        assert observation.invalidated_at is not None
        token = session.get(AutomationToken, token_id)
        assert token.secret_hash != headers["Authorization"].split(".")[1]
        assert token.last_used_at is not None
        writes = session.scalars(
            select(AutomationAudit).where(AutomationAudit.rows_changed > 0)
        ).all()
        assert {event.endpoint for event in writes} == {
            f"POST {API}/sales/bulk",
            f"POST {API}/sales/{undo_id}/undo",
        }
    assert (
        client.post(
            f"/settings/api-tokens/{token_id}/revoke?world=dofus-tal-kasha",
            headers=UI_AUTH,
            follow_redirects=False,
        ).status_code
        == 303
    )
    assert client.get(f"{API}/listings", headers=headers).status_code == 401


def test_wrong_scope_expiry_and_rate_limit(hosted, monkeypatch):
    client, factory = hosted
    headers, token_id = issue_token(client, ["read"])
    assert (
        client.post(
            f"{API}/prices/bulk",
            headers=headers,
            json={"pasted": "Synthetic ore - 123", "dry_run": True},
        ).status_code
        == 403
    )
    assert client.get(f"{API}/prices", headers=headers).status_code == 200
    monkeypatch.setattr(automation, "READ_RATE_LIMIT", 1)
    result = client.get(f"{API}/prices", headers=headers)
    assert result.status_code == 429
    assert result.headers["retry-after"] == "60"
    with factory() as session:
        session.get(AutomationToken, token_id).expires_at = utc_now() - timedelta(seconds=1)
        session.commit()
    assert client.get(f"{API}/prices", headers=headers).status_code == 401


def test_prices_listings_plans_and_export(hosted):
    client, _ = hosted
    headers, _ = issue_token(client, list(automation.SCOPES))
    price = {"pasted": "Synthetic ore - 123"}
    preview = client.post(f"{API}/prices/bulk", headers=headers, json={**price, "dry_run": True})
    assert preview.status_code == 200, preview.text
    changed = client.post(
        f"{API}/prices/bulk",
        headers=headers,
        json={
            **price,
            "dry_run": False,
            "preview_id": preview.json()["preview_id"],
        },
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["rows_changed"] == 1
    price_receipt = changed.json()["rows"][0]
    assert price_receipt["source"] == "manual"
    assert price_receipt["confidence"] == 95
    history_url = f"{API}/prices/{price_receipt['item_uuid']}/history"
    history = client.get(history_url, headers=headers).json()["rows"]
    assert history[0]["observation_uuid"] == price_receipt["observation_uuid"]

    line = {"name": "Synthetic ring", "quantity": 2, "price": 100}
    preview = client.post(
        f"{API}/listings/bulk", headers=headers, json={"lines": [line], "dry_run": True}
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["rows"][0]["warnings"]
    large_preview = client.post(
        f"{API}/listings/bulk",
        headers=headers,
        json={"lines": [{**line, "quantity": 187}], "dry_run": True},
    )
    assert large_preview.json()["can_apply"] is True
    listings = client.post(
        f"{API}/listings/bulk",
        headers=headers,
        json={"lines": [line], "dry_run": False, "preview_id": preview.json()["preview_id"]},
    )
    assert listings.status_code == 200, listings.text
    receipt = listings.json()["rows"]
    assert len(receipt) == 2
    assert len({row["observation_uuid"] for row in receipt}) == 2
    assert len({row["listing_uuid"] for row in receipt}) == 2
    assert {row["status"] for row in receipt} == {"current", "recorded"}
    assert all(
        row["source"] == "manual" and row["conflict"] and not row["protected"] for row in receipt
    )
    history_url = f"{API}/prices/{receipt[0]['item_uuid']}/history"
    history = client.get(history_url, headers=headers).json()["rows"]
    assert {row["observation_uuid"] for row in history[:2]} == {
        row["observation_uuid"] for row in receipt
    }

    saved = client.get(f"{API}/plans", headers=headers).json()["rows"][0]
    url = f"{API}/plans/{saved['uuid']}/status"
    preview = client.post(url, headers=headers, json={"status": "listed", "dry_run": True})
    updated = client.post(
        url,
        headers=headers,
        json={
            "status": "listed",
            "dry_run": False,
            "preview_id": preview.json()["preview_id"],
        },
    )
    assert updated.json()["rows_changed"] == 1
    assert client.get(f"{API}/plans", headers=headers).json()["rows"][0]["status"] == "listed"
    assert client.get(f"{API}/recipes", headers=headers).json()["rows"][0]["ingredients"]
    assert client.get(f"{API}/export", headers=headers).content.startswith(b"PK")


def test_price_confidence_protects_manual_and_surfaces_history_queue_and_cost(hosted, monkeypatch):
    from dofus_touch_economy.routers import automation_api

    client, _ = hosted
    headers, _ = issue_token(client, ["read", "write:prices"])

    def enter(payload):
        endpoint = f"{API}/prices/bulk"
        preview = client.post(endpoint, headers=headers, json={**payload, "dry_run": True})
        assert preview.status_code == 200, preview.text
        applied = client.post(
            endpoint,
            headers=headers,
            json={
                **payload,
                "dry_run": False,
                "preview_id": preview.json()["preview_id"],
            },
        )
        assert applied.status_code == 200, applied.text
        return applied.json()["rows"][0]

    assert enter({"pasted": "Synthetic ore - 43000"})["confidence"] == 95
    average = enter(
        {
            "source": "online",
            "lines": [
                {"name": "Synthetic ore", "price": 23000, "source": "screenshot_average"},
            ],
        }
    )
    assert average["source"] == "screenshot_average"
    assert average["confidence"] == 60
    assert average["conflict"] is True
    assert average["status"] == "protected" and average["protected"] is True
    assert UUID(average["observation_uuid"])

    def ore_price():
        prices = client.get(f"{API}/prices", headers=headers).json()["rows"]
        return next(row for row in prices if row["item"] == "Synthetic ore")

    current = ore_price()
    assert current["price"] == "43000"
    assert current["confidence"] == 95
    assert current["conflict"] is True
    item_id = current["item_uuid"]
    history = client.get(f"{API}/prices/{item_id}/history", headers=headers).json()["rows"]
    assert history[0]["source"] == "screenshot_average" and history[0]["current"] is False
    assert history[0]["conflict"] is True
    assert history[1]["current"] is True

    queued = client.get(f"{API}/prices/reprice-queue", headers=headers).json()["rows"]
    assert queued[0]["item"] == "Synthetic ore"
    assert queued[0]["active_listing_units"] == 2
    assert queued[0]["value_at_stake"] == "86000"
    assert "Conflicting screenshot_average observation" in queued[0]["reasons"]

    recipe = client.get(f"{API}/recipes", headers=headers).json()["rows"][0]
    assert recipe["cost_confidence"] == {
        "recipe_cost": "86000",
        "confidence": 95,
        "weakest_ingredient": "Synthetic ore",
        "missing_ingredients": [],
    }
    listing = client.get(f"{API}/listings?status=active", headers=headers).json()["rows"][0]
    assert listing["estimated_profit_each"] == "-85200"
    assert listing["cost_confidence"] == recipe["cost_confidence"]

    reference = utc_now()
    monkeypatch.setattr(automation_api, "utc_now", lambda: reference + timedelta(days=7))
    assert ore_price()["confidence"] == 87
    monkeypatch.setattr(automation_api, "utc_now", lambda: reference + timedelta(days=14))
    stale = ore_price()
    assert stale["stale"] is True
    assert stale["price"] == "23000"
    assert stale["confidence"] == 38


def test_force_price_requires_matching_privileged_preview_and_preserves_history(hosted):
    client, factory = hosted
    basic, _ = issue_token(client, ["read", "write:prices"])
    headers, token_id = issue_token(client, ["read", "write:prices", automation.FORCE_PRICE_SCOPE])
    url = f"{API}/prices/bulk"

    def preview(payload):
        response = client.post(url, headers=headers, json={**payload, "dry_run": True})
        assert response.status_code == 200, response.text
        return response.json()

    manual = {"pasted": "Synthetic ore - 8700"}
    manual_id = preview(manual)["preview_id"]
    forced = {"pasted": "Synthetic ore - 15000", "source": "screenshot_pack", "force": True}
    assert client.post(url, headers=basic, json={**forced, "dry_run": True}).status_code == 403
    assert client.post(url, headers=headers, json={**forced, "dry_run": False}).status_code == 409
    assert (
        client.post(
            url, headers=headers, json={**forced, "source": "online", "dry_run": True}
        ).status_code
        == 422
    )
    premature = preview(forced)
    assert (
        client.post(
            url, headers=headers, json={**manual, "dry_run": False, "preview_id": manual_id}
        ).status_code
        == 200
    )
    assert (
        client.post(
            url,
            headers=headers,
            json={
                **forced,
                "dry_run": False,
                "preview_id": premature["preview_id"],
            },
        ).status_code
        == 409
    )
    dry_run = preview(forced)
    planned = dry_run["rows"][0]
    assert planned["previous"]["total_price"] == 8700
    assert planned["forced"] and planned["conflict"] and not planned["protected"]
    assert planned["observation_uuid"] is None
    confirmation = {**forced, "dry_run": False, "preview_id": dry_run["preview_id"]}
    assert (
        client.post(url, headers=headers, json={**confirmation, "force": False}).status_code == 409
    )
    result = client.post(url, headers=headers, json=confirmation)
    assert result.status_code == 200, result.text
    assert client.post(url, headers=headers, json=confirmation).status_code == 409
    receipt = result.json()
    assert receipt["rows_changed"] == 1
    saved = receipt["rows"][0]
    assert saved["forced"] and saved["status"] == "current" and saved["confidence"] == 80
    prices = client.get(f"{API}/prices?search=Synthetic%20ore", headers=headers).json()["rows"]
    assert prices[0]["price"] == "15000" and prices[0]["forced"]
    history = client.get(f"{API}/prices/{saved['item_uuid']}/history", headers=headers).json()[
        "rows"
    ]
    assert history[0]["current"] and history[0]["source"] == "screenshot_pack"
    assert history[1]["price"] == "8700"
    assert not history[1]["current"] and not history[1]["invalidated"]
    recipe = client.get(f"{API}/recipes", headers=headers).json()["rows"][0]
    assert recipe["cost_confidence"]["recipe_cost"] == "30000"
    with factory() as session:
        observed = session.scalar(
            select(PriceObservation).where(PriceObservation.uuid == UUID(saved["observation_uuid"]))
        )
        event = session.get(AutomationAudit, UUID(receipt["audit_id"]))
        assert observed.override_audit_id == event.id
        assert event.token_id == token_id and event.rows_changed == 1
    newer = {"pasted": "Synthetic ore - 16000"}
    response = client.post(
        url,
        headers=headers,
        json={**newer, "dry_run": False, "preview_id": preview(newer)["preview_id"]},
    )
    assert response.status_code == 200, response.text
    prices = client.get(f"{API}/prices?search=Synthetic%20ore", headers=headers).json()["rows"]
    assert prices[0]["price"] == "16000" and not prices[0]["forced"]


def test_corroboration_requires_distinct_recent_sources():
    from dofus_touch_economy.models import PriceObservation
    from dofus_touch_economy.price_confidence import confidence_of

    now = utc_now()

    def sample(source, total_price, age=0):
        observed = now - timedelta(days=age)
        return PriceObservation(
            source=source,
            contributor_id="owner",
            observed_at=observed,
            total_price=total_price,
            lot_quantity=1,
        )

    manual = sample("manual", 400)
    duplicate = sample("manual", 401)
    old_pack = sample("screenshot_pack", 420, 14)
    close_pack = sample("screenshot_pack", 420)
    assert confidence_of(manual, [manual, duplicate, old_pack], now).confidence == 95
    assert confidence_of(manual, [manual, close_pack], now).confidence == 100
    assert confidence_of(sample("game_average", 410, 35), [manual], now).confidence == 10


def test_listing_evidence_freezes_cost_and_preserves_comparable_history(hosted):
    from dofus_touch_economy.models import ComparableAsk, Item, ListingEvent, PriceObservation

    client, factory = hosted
    headers, _ = issue_token(client, ["read", "write:listings", "write:sales"])

    def confirm(endpoint, payload):
        url = f"{API}{endpoint}"
        preview = client.post(url, headers=headers, json={**payload, "dry_run": True})
        assert preview.status_code == 200, preview.text
        applied = client.post(
            url,
            headers=headers,
            json={**payload, "dry_run": False, "preview_id": preview.json()["preview_id"]},
        )
        assert applied.status_code == 200, applied.text
        return applied.json()

    with factory() as session:
        ore = session.scalar(select(Item).where(Item.normalized_name == "synthetic ore"))
        ore_uuid = str(ore.uuid)
        ore_id = ore.id

    created = confirm(
        "/listings/bulk",
        {
            "lines": [
                {
                    "name": "Synthetic ring",
                    "quantity": 2,
                    "price": 1200,
                    "lowest_ask": 1350,
                    "roll_label": "High vitality",
                    "actual_ingredient_prices": {ore_uuid: 109},
                }
            ]
        },
    )["rows"]
    first, second = created
    listing_id = first["listing_uuid"]
    assert first["cost_snapshot"]["status"] == "actual"
    assert first["cost_snapshot"]["unit_cost"] == "218"
    assert first["cost_snapshot"] == second["cost_snapshot"]
    assert first["comparable_ask"]["uuid"] == second["comparable_ask"]["uuid"]

    with factory() as session:
        session.add(
            PriceObservation(
                item_id=ore_id,
                lot_quantity=1,
                total_price=210,
                observed_at=utc_now(),
                market_context="Tal Kasha",
                source="manual",
            )
        )
        session.commit()

    def current():
        return next(
            row
            for row in client.get(f"{API}/listings", headers=headers).json()["rows"]
            if row["uuid"] == listing_id
        )

    started = current()["listed_at"]
    confirm(
        f"/listings/{listing_id}/reprice",
        {
            "asking_price": 1250,
            "lowest_ask": 1500,
            "roll_label": "High vitality",
        },
    )
    confirm(
        f"/listings/{listing_id}/reprice",
        {
            "asking_price": 1275,
            "lowest_ask": 1200,
            "roll_label": "High vitality",
            "ask_observed_at": (utc_now() - timedelta(days=1)).isoformat(),
        },
    )
    active = current()
    assert active["listed_at"] == started
    assert active["comparable_ask"]["price"] == 1500
    assert active["forward_profit_each"] == "1080"

    sale = confirm(
        "/sales/bulk",
        {
            "lines": [{"name": "Synthetic ring", "quantity": 1, "price": 1275}],
        },
    )
    sold = current()
    assert sold["status"] == "sold"
    assert sold["sale_time_approximate"]
    assert Decimal(sold["realized_profit_each"]) == 1057
    assert sold["cost_snapshot"] == first["cost_snapshot"]
    undone = client.post(f"{API}/sales/{sale['undo_id']}/undo", headers=headers, json={})
    assert undone.status_code == 200, undone.text
    confirm(f"/listings/{listing_id}/reprice", {"asking_price": 1510, "roll_label": "Low vitality"})
    assert current()["comparable_ask"] is None

    events = client.get(
        f"{API}/listing-events", params={"listing_uuid": listing_id}, headers=headers
    ).json()["rows"]
    assert [row["kind"] for row in events] == [
        "repriced",
        "sale_reversed",
        "sold",
        "repriced",
        "repriced",
        "listed",
    ]
    assert events[2]["approximate_since"] == events[-1]["listed_at"]
    assert events[3]["comparable_ask"]["price"] == 1200
    assert all(row["listed_at"] == events[-1]["listed_at"] for row in events)
    with factory(info={"owner_id": "other"}) as session:
        assert session.scalars(select(ListingEvent)).all() == []
        assert session.scalars(select(ComparableAsk)).all() == []


def test_incomplete_listing_cost_stays_unknown_and_withdrawal_keeps_history(hosted):
    from dofus_touch_economy.models import Item, PriceObservation, SaleListing
    from dofus_touch_economy.services.sales import SalesService

    client, factory = hosted
    headers, _ = issue_token(client, ["read", "write:listings", "write:sales"])
    with factory() as session:
        ore = session.scalar(select(Item).where(Item.normalized_name == "synthetic ore"))
        ore_id = ore.id
        for quote in session.scalars(
            select(PriceObservation).where(PriceObservation.item_id == ore_id)
        ):
            quote.invalidated_at = utc_now()
            quote.invalidation_reason = "Synthetic test"
        session.commit()

    command = {"pasted": "Synthetic ring ×2 @ 1500 | low=1,600"}
    preview = client.post(
        f"{API}/listings/bulk", headers=headers, json={**command, "dry_run": True}
    )
    assert preview.status_code == 200, preview.text
    receipt = client.post(
        f"{API}/listings/bulk",
        headers=headers,
        json={
            **command,
            "dry_run": False,
            "preview_id": preview.json()["preview_id"],
        },
    )
    assert receipt.status_code == 200, receipt.text
    sold, withdrawn = receipt.json()["rows"]
    assert sold["cost_snapshot"]["status"] == "incomplete"
    assert sold["comparable_ask"]["roll_unknown"] is True
    with factory() as session:
        session.add(
            PriceObservation(
                item_id=ore_id,
                lot_quantity=1,
                total_price=50,
                observed_at=utc_now(),
                market_context="Tal Kasha",
                source="manual",
            )
        )
        session.commit()
        service = SalesService(session, "Tal Kasha")
        response = service.mark_sold(UUID(sold["listing_uuid"]))
        assert response.recipe_cost is None and response.profit is None
        service.delete(UUID(withdrawn["listing_uuid"]))
        assert (
            session.scalar(
                select(SaleListing).where(SaleListing.uuid == UUID(withdrawn["listing_uuid"]))
            )
            is None
        )
    history = client.get(
        f"{API}/listing-events", params={"listing_uuid": withdrawn["listing_uuid"]}, headers=headers
    )
    assert [row["kind"] for row in history.json()["rows"]] == ["withdrawn", "listed"]


def test_bulk_reprice_reserves_oldest_listings_and_preserves_history(hosted):
    from dofus_touch_economy.models import SaleListing

    client, factory = hosted
    headers, _ = issue_token(client, ["read", "write:listings"])
    url = f"{API}/listings/reprice/bulk"
    with factory() as session:
        original = session.scalar(select(SaleListing).where(SaleListing.date_sold.is_(None)))
        newer = SaleListing(
            item_id=original.item_id,
            lot_quantity=1,
            asking_price=850,
            selling_started_at=original.selling_started_at + timedelta(days=1),
        )
        session.add(newer)
        session.flush()
        oldest_id, newer_id = str(original.uuid), str(newer.uuid)
        session.commit()

    def listings():
        response = client.get(f"{API}/listings", headers=headers)
        return {row["uuid"]: row for row in response.json()["rows"]}

    before = listings()
    command = {
        "pasted": (
            "Synthetic Ring ×1 @ 1,200 | low=1,300 | roll=High vitality\n"
            "Synthetic ring ×2 @ 1,100\n"
            "Unknown ring ×1 @ 900"
        )
    }
    dry_run = {**command, "dry_run": True}
    assert client.post(f"{url}?world=touch-blair", headers=headers, json=dry_run).status_code == 403
    read_only, _ = issue_token(client, ["read"])
    assert client.post(url, headers=read_only, json=dry_run).status_code == 403
    preview = client.post(url, headers=headers, json=dry_run)
    assert preview.status_code == 200, preview.text
    first, partial, missing = preview.json()["rows"]
    assert (first["status"], first["available"], first["matched_count"]) == ("Matched", 2, 1)
    assert first["matching"][0]["listing_uuid"] == oldest_id
    assert (partial["status"], partial["available"], partial["matched_count"]) == (
        "Quantity exceeds active",
        1,
        1,
    )
    assert partial["matching"][0]["listing_uuid"] == newer_id
    assert missing["status"] == "Not found"
    assert listings() == before

    confirm = {**command, "dry_run": False, "preview_id": preview.json()["preview_id"]}
    assert (
        client.post(url, headers=headers, json={**confirm, "preview_id": None}).status_code == 409
    )
    result = client.post(url, headers=headers, json=confirm)
    assert result.status_code == 200, result.text
    assert result.json()["rows_changed"] == 2 and result.json()["audit_id"]
    assert client.post(url, headers=headers, json=confirm).status_code == 409

    after = listings()
    assert set(after) == set(before)
    assert after[oldest_id]["price"] == "1200"
    assert after[newer_id]["price"] == "1100"
    assert after[oldest_id]["roll_label"] == "High vitality"
    assert after[oldest_id]["comparable_ask"]["price"] == 1300
    for listing_id, listing in after.items():
        assert listing["listed_at"] == before[listing_id]["listed_at"]
        if listing["status"] == "sold":
            assert listing == before[listing_id]
    history = client.get(
        f"{API}/listing-events", params={"listing_uuid": oldest_id}, headers=headers
    ).json()["rows"]
    assert [event["kind"] for event in history] == ["repriced"]
    assert history[0]["previous_price"] == 800
    with factory(info={"owner_id": "other"}) as session:
        assert [row.asking_price for row in session.scalars(select(SaleListing))] == [9000]


def test_bulk_reprice_rejects_ambiguous_names_and_stale_receipts(hosted):
    from dofus_touch_economy.models import Item, SaleListing

    client, factory = hosted
    headers, _ = issue_token(client, ["write:listings"])
    url = f"{API}/listings/reprice/bulk"
    with factory() as session:
        original = session.scalar(select(SaleListing).where(SaleListing.date_sold.is_(None)))
        variant = Item(
            display_name=original.item.display_name,
            normalized_name=original.item.normalized_name,
            identity_category="variant",
        )
        session.add(
            SaleListing(
                item=variant, lot_quantity=1, asking_price=950, selling_started_at=utc_now()
            )
        )
        item_id, listing_id = str(original.item.uuid), original.uuid
        session.commit()

    line = {"name": "Synthetic ring", "quantity": 1, "price": 1100}
    preview = client.post(url, headers=headers, json={"lines": [line], "dry_run": True})
    assert preview.status_code == 200, preview.text
    assert preview.json()["rows"][0]["status"] == "Ambiguous name"
    assert preview.json()["preview_id"] is None

    command = {"lines": [{**line, "item_uuid": item_id}]}
    preview = client.post(url, headers=headers, json={**command, "dry_run": True})
    assert preview.json()["rows"][0]["matching"][0]["listing_uuid"] == str(listing_id)
    reprice_url = f"{API}/listings/{listing_id}/reprice"
    single = {"asking_price": 800}
    # A same-price relist still changes the event and invalidates the bulk preview.
    single_preview = client.post(reprice_url, headers=headers, json={**single, "dry_run": True})
    single_result = client.post(
        reprice_url,
        headers=headers,
        json={**single, "dry_run": False, "preview_id": single_preview.json()["preview_id"]},
    )
    assert single_result.status_code == 200, single_result.text
    stale = client.post(
        url,
        headers=headers,
        json={**command, "dry_run": False, "preview_id": preview.json()["preview_id"]},
    )
    assert stale.status_code == 409, stale.text
    with factory() as session:
        assert list(session.scalars(select(SaleListing.asking_price).order_by(SaleListing.id))) == [
            800,
            700,
            950,
        ]


def test_craftable_confidence_matches_restocks_rankings_and_visible_badges(hosted, monkeypatch):
    from datetime import UTC, datetime

    from dofus_touch_economy.models import Item, PriceObservation, SaleListing
    from dofus_touch_economy.routers import automation_api
    from dofus_touch_economy.services import craftable_confidence

    client, factory = hosted
    now = datetime(2026, 12, 25, tzinfo=UTC)
    monkeypatch.setattr(automation_api, "utc_now", lambda: now)
    monkeypatch.setattr(craftable_confidence, "utc_now", lambda: now)
    with factory() as session:
        ring = session.scalar(select(Item).where(Item.normalized_name == "synthetic ring"))
        active = session.scalar(
            select(SaleListing).where(
                SaleListing.item_id == ring.id, SaleListing.date_sold.is_(None)
            )
        )
        session.delete(active)
        manual_price = PriceObservation(
            item_id=ring.id,
            lot_quantity=1,
            total_price=900,
            observed_at=now,
            market_context="Tal Kasha",
            source="manual",
        )
        session.add(manual_price)
        session.commit()
        ring_uuid, manual_price_uuid = ring.uuid, manual_price.uuid
        ore_uuid = session.scalar(select(Item.uuid).where(Item.normalized_name == "synthetic ore"))

    headers, _ = issue_token(client, ["read"])
    keys = {
        "overall_confidence",
        "tier",
        "band",
        "equipment_confidence",
        "ingredient_confidence",
        "weakest_inputs",
        "missing_inputs",
        "stale_inputs",
        "top_recheck_gain",
    }
    scores = []
    for path in ("recipes", "restock", "rankings"):
        url = f"{API}/{path}"
        response = client.get(url, headers=headers, params={"limit": 1})
        assert response.status_code == 200, response.text
        rows = response.json()["rows"]
        assert len(rows) == 1
        scores.append({key: rows[0][key] for key in keys})
        assert client.get(url, headers=headers, params={"offset": 1}).json()["rows"] == []
        assert client.get(url, headers=headers, params={"world": "touch-blair"}).status_code == 403
    assert scores[0] == scores[1] == scores[2]
    score = scores[0]
    assert (score["overall_confidence"], score["tier"], score["band"]) == (
        93,
        "gold",
        "craft-ready",
    )
    assert score["equipment_confidence"] == 95 and score["ingredient_confidence"] == 91
    assert score["top_recheck_gain"] == {"kind": "ingredient", "item": "Synthetic ore", "points": 2}

    for page in ("/recipes", "/best-sellers", "/out-of-stock-items"):
        response = client.get(f"{page}?world=dofus-tal-kasha", headers=UI_AUTH)
        assert response.status_code == 200, response.text
        assert 'aria-label="Gold confidence 93 out of 100"' in response.text
        assert "Top recheck: Synthetic ore (+2 points)." in response.text
        blair = client.get(f"{page}?world=touch-blair", headers=UI_AUTH)
        assert blair.status_code == 200, blair.text
        assert 'class="craft-confidence-badge' not in blair.text

    item_url = f"/items/{ring_uuid}?world=dofus-tal-kasha"
    detail = client.get(item_url, headers=UI_AUTH)
    assert detail.status_code == 200, detail.text
    assert 'id="item-craft-confidence"' in detail.text
    assert 'aria-label="Gold confidence 93 out of 100"' in detail.text
    assert '<span class="craft-confidence-medal" aria-hidden="true">93</span>' in detail.text
    ore = client.get(f"/items/{ore_uuid}?world=dofus-tal-kasha", headers=UI_AUTH)
    assert ore.status_code == 200, ore.text
    assert 'class="craft-confidence-badge' not in ore.text

    updated = client.post(
        f"/price-observations/{manual_price_uuid}/invalidation",
        headers={**UI_AUTH, "HX-Request": "true"},
        data={"world": "dofus-tal-kasha", "reason": "Synthetic badge refresh"},
    )
    assert updated.status_code == 200, updated.text
    assert 'id="item-craft-confidence" hx-swap-oob="outerHTML"' in updated.text
    assert 'aria-label="Silver confidence 89 out of 100"' in updated.text
    assert '<span class="craft-confidence-medal" aria-hidden="true">89</span>' in updated.text


def test_bulk_withdraw_matches_price_oldest_first_and_preserves_history(hosted):
    from dofus_touch_economy.models import SaleListing

    client, factory = hosted
    headers, _ = issue_token(client, ["read", "write:listings"])
    url = f"{API}/listings/withdraw/bulk"
    with factory() as session:
        oldest = session.scalar(select(SaleListing).where(SaleListing.date_sold.is_(None)))
        session.add(
            SaleListing(
                item_id=oldest.item_id,
                asking_price=oldest.asking_price,
                lot_quantity=1,
                selling_started_at=oldest.selling_started_at + timedelta(days=1),
            )
        )
        oldest_uuid = str(oldest.uuid)
        session.commit()
    pasted = "Synthetic Ring ×1 @ 800\nSynthetic Ring ×1 @ 999\nUnknown Ring ×1 @ 800"
    command = {"pasted": pasted, "dry_run": True}
    read_only, _ = issue_token(client, ["read"])
    assert client.post(url, headers=read_only, json=command).status_code == 403
    preview = client.post(url, headers=headers, json=command)
    assert preview.status_code == 200, preview.text
    data = preview.json()
    assert [row["status"] for row in data["rows"]] == ["Matched", "Price mismatch", "Not found"]
    assert data["rows"][0]["matching"][0]["listing_uuid"] == oldest_uuid
    assert data["rows"][0]["available"] == 2

    confirm = {**command, "dry_run": False, "preview_id": data["preview_id"]}
    edited = {**confirm, "pasted": pasted.replace("×1 @ 800", "×2 @ 800", 1)}
    assert client.post(url, headers=headers, json=edited).status_code == 409
    response = client.post(url, headers=headers, json=confirm)
    assert response.status_code == 200, response.text
    assert response.json()["rows_changed"] == 1
    assert client.post(url, headers=headers, json=confirm).status_code == 409

    listings = client.get(f"{API}/listings", headers=headers).json()["rows"]
    assert oldest_uuid not in {row["uuid"] for row in listings}
    assert sorted(row["status"] for row in listings) == ["active", "sold"]
    history = client.get(
        f"{API}/listing-events", params={"listing_uuid": oldest_uuid}, headers=headers
    ).json()["rows"]
    assert [event["kind"] for event in history] == ["withdrawn"]
    with factory(info={"owner_id": "other"}) as session:
        assert [row.asking_price for row in session.scalars(select(SaleListing))] == [9000]


def test_automation_item_search_and_separate_rate_limits(hosted, monkeypatch):
    client, _ = hosted
    headers, _ = issue_token(client, ["read", "write:listings"])
    for path, key in (("recipes", "search"), ("prices", "search"), ("listings", "item")):
        match = client.get(f"{API}/{path}", params={key: "  SYNTHETIC RING  "}, headers=headers)
        assert match.status_code == 200, match.text
        assert match.json()["rows"]
        assert all(row["item"].casefold() == "synthetic ring" for row in match.json()["rows"])
        contains = client.get(f"{API}/{path}", params={key: "etic ri"}, headers=headers)
        assert contains.json() == match.json()
        missing = client.get(f"{API}/{path}", params={key: "%"}, headers=headers)
        assert missing.json()["rows"] == []

    monkeypatch.setattr(automation, "READ_RATE_LIMIT", 9)
    monkeypatch.setattr(automation, "RATE_LIMIT", 1)
    assert client.get(f"{API}/listings", headers=headers).status_code == 429
    url = f"{API}/listings/withdraw/bulk"
    command = {"pasted": "Synthetic Ring ×1 @ 800", "dry_run": True}
    assert client.post(url, headers=headers, json=command).status_code == 200
    assert client.post(url, headers=headers, json=command).status_code == 429


def test_restock_uses_comparable_ask_and_verified_recipe_for_buy_list(hosted):
    from dofus_touch_economy.models import ComparableAsk, Item, SaleListing

    client, factory = hosted
    headers, _ = issue_token(client, ["read", "write:listings"])
    command = {"dry_run": True, "pasted": "Synthetic Ring ×1 @ 800"}
    url = f"{API}/listings/withdraw/bulk"
    preview = client.post(url, headers=headers, json=command).json()
    removed = client.post(
        url,
        headers=headers,
        json={**command, "dry_run": False, "preview_id": preview["preview_id"]},
    )
    assert removed.status_code == 200, removed.text

    restock_url = f"{API}/restock"
    data = client.get(restock_url, headers=headers).json()
    assert data["total"] == 1
    assert data["rows"][0]["comparable_ask"] is None
    assert data["rows"][0]["net_profit_each"] is None
    assert data["buy_list"] == ""

    with factory() as session:
        ring = session.scalar(select(Item).where(Item.normalized_name == "synthetic ring"))
        assert session.scalar(select(SaleListing).where(SaleListing.date_sold.is_(None))) is None
        now = utc_now()
        session.add_all(
            [
                ComparableAsk(
                    item_id=ring.id,
                    asking_price=250_000,
                    source="manual",
                    observed_at=now - timedelta(hours=1),
                    recorded_at=now,
                ),
                ComparableAsk(
                    item_id=ring.id,
                    asking_price=9_000_000,
                    source="manual",
                    roll_label="High vitality",
                    observed_at=now,
                    recorded_at=now,
                ),
            ]
        )
        session.commit()
    data = client.get(restock_url, headers=headers).json()
    row = data["rows"][0]
    assert row["comparable_ask"]["price"] == 250_000
    assert Decimal(row["net_profit_each"]) == 244_800
    assert row["suggested_restock_quantity"] == 2
    assert row["passes_profit_gates"]
    assert row["overall_confidence"] is not None
    assert data["buy_list"] == "Synthetic ore\n×4"


def test_stale_prices_uses_separate_age_thresholds_and_flags_weakest_inputs(hosted):
    from dofus_touch_economy.models import ComparableAsk, Item, PriceObservation

    client, factory = hosted
    headers, _ = issue_token(client, ["read"])
    now = utc_now()
    with factory() as session:
        ore = session.scalar(select(Item).where(Item.normalized_name == "synthetic ore"))
        ring = session.scalar(select(Item).where(Item.normalized_name == "synthetic ring"))
        quote = session.scalar(select(PriceObservation).where(PriceObservation.item_id == ore.id))
        quote.observed_at = now - timedelta(days=8)
        session.add(
            ComparableAsk(
                item_id=ring.id,
                asking_price=1000,
                source="manual",
                observed_at=now - timedelta(hours=25),
                recorded_at=now,
            )
        )
        session.commit()
    url = f"{API}/prices/stale"
    response = client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    rows = {row["kind"]: row for row in response.json()["rows"]}
    assert rows["ingredient"]["item"] == "Synthetic ore" and rows["ingredient"]["stale"]
    assert rows["equipment"]["stale"] and rows["equipment"]["comparable_ask"]["price"] == 1000
    assert rows["equipment"]["weakest_inputs"]
    later = client.get(url, headers=headers, params={"ingredient_days": 9, "equipment_hours": 26})
    assert all(not row["stale"] and row["low_confidence"] for row in later.json()["rows"])


def test_profit_analytics_keeps_historical_cost_and_price_test_cutoffs(hosted):
    import json

    from dofus_touch_economy.models import Item, ListingCostSnapshot, ListingEvent, SaleListing

    client, factory = hosted
    headers, _ = issue_token(client, ["read"])
    now = utc_now()
    with factory() as session:
        ring = session.scalar(select(Item).where(Item.normalized_name == "synthetic ring"))
        uuid = ring.uuid
        snapshot = ListingCostSnapshot(
            item_id=ring.id,
            captured_at=now - timedelta(days=3),
            details_json=json.dumps({"unit_cost": "400", "ingredients": []}),
        )
        for listing in session.scalars(select(SaleListing)):
            listing.selling_started_at = now - timedelta(days=3)
            if listing.date_sold is not None:
                listing.date_sold = listing.selling_started_at + timedelta(hours=30)
            session.add(
                ListingEvent(
                    listing_uuid=listing.uuid,
                    item_id=ring.id,
                    kind="listed",
                    original_listed_at=listing.selling_started_at,
                    occurred_at=listing.selling_started_at,
                    asking_price=800,
                    cost_snapshot=snapshot,
                )
            )
            if listing.date_sold is not None:
                session.add(
                    ListingEvent(
                        listing_uuid=listing.uuid,
                        item_id=ring.id,
                        kind="sold",
                        original_listed_at=listing.selling_started_at,
                        occurred_at=listing.date_sold,
                        asking_price=700,
                        cost_snapshot=snapshot,
                    )
                )
        session.commit()
    report = client.get(f"{API}/analytics/profit", headers=headers).json()
    item = report["by_item"][0]
    assert item["sell_through"] == "0.5"
    assert Decimal(item["days_to_sell"]) == Decimal("1.25")
    assert Decimal(item["realized_profit"]) == 300
    assert Decimal(item["capital_days"]) > 1600
    assert report["by_profession"][0]["profession"] == "Jeweller"

    response = client.get(
        f"{API}/analytics/price-tests", headers=headers, params={"item_uuid": str(uuid)}
    )
    assert response.status_code == 200, response.text
    first, second = response.json()["rows"][0]["cutoffs"]
    assert (first["sold_count"], first["still_listed_count"]) == (0, 2)
    assert (second["sold_count"], second["still_listed_count"]) == (1, 1)
    assert Decimal(second["profit_per_listing_slot"]) == 150


def test_inventory_reconciliation_counts_units_without_changing_listings(hosted):
    from dofus_touch_economy.models import SaleListing

    client, factory = hosted
    headers, _ = issue_token(client, ["read"])
    with factory() as session:
        listing = session.scalar(select(SaleListing).where(SaleListing.date_sold.is_(None)))
        listing.lot_quantity = 3
        session.commit()
    url = f"{API}/inventory/reconcile"
    response = client.post(
        url,
        headers=headers,
        json={"pasted": "synthetic ring ×2\nSynthetic ore - 4\nUnknown Item ×1"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    ore, ring = data["rows"]
    assert ore["missing_from_listings"] == 4
    assert ring["listed_quantity"] == 3 and ring["extra_listings"] == 1
    assert data["unresolved"][0]["status"] == "Not found"
    empty = client.post(url, headers=headers, json={"lines": []}).json()
    assert empty["rows"][0]["extra_listings"] == 3
    active = client.get(f"{API}/listings?status=active", headers=headers).json()["rows"]
    assert len(active) == 1 and active[0]["quantity"] == 3


def test_kamas_tracker_records_plan_variance_and_stale_evidence(hosted):
    import json

    from dofus_touch_economy.models import CraftingPlan, KamasEntry, PriceObservation, Recipe

    client, factory = hosted
    headers, _ = issue_token(client, ["read", "write:kamas"])
    url = f"{API}/kamas"
    with factory() as session:
        plan = session.scalar(select(CraftingPlan))
        batch = str(plan.uuid)
        saved = json.loads(plan.plan_json)
        saved["steps"] = [{"recipe_uuid": str(session.scalar(select(Recipe.uuid)))}]
        plan.plan_json = json.dumps(saved)
        quote = session.scalar(
            select(PriceObservation).where(PriceObservation.source != "sale_completed")
        )
        quote.recorded_at = plan.created_at - timedelta(days=1)
        quote.observed_at = plan.created_at - timedelta(days=8)
        session.commit()
    with factory(info={"owner_id": "other"}) as session:
        other = CraftingPlan(profession="Jeweller", plan_json="{}")
        session.add(other)
        session.commit()
        other_batch = str(other.uuid)

    command = {"batch": batch, "before": 1000, "after": 750, "note": "Synthetic purchase"}
    wrong_scope, _ = issue_token(client, ["read", "write:plans"])
    assert client.post(url, headers=wrong_scope, json=command).status_code == 403
    assert (
        client.post(url, headers=headers, json={**command, "batch": other_batch}).status_code == 404
    )
    preview = client.post(url, headers=headers, json=command)
    assert preview.status_code == 200, preview.text
    data = preview.json()
    assert data["spent"] == 250 and Decimal(data["variance"]) == 50
    assert data["stale_ingredient_suspects"][0]["item"] == "Synthetic ore"
    assert client.get(url, headers=headers).json()["rows"] == []

    confirm = {**command, "dry_run": False, "preview_id": data["preview_id"]}
    assert client.post(url, headers=headers, json={**confirm, "after": 751}).status_code == 409
    receipt = client.post(url, headers=headers, json=confirm)
    assert receipt.status_code == 200, receipt.text
    assert receipt.json()["rows_changed"] == 1
    assert client.post(url, headers=headers, json=confirm).status_code == 409
    assert client.post(url, headers=headers, json=command).status_code == 409
    assert client.get(url, headers=headers).json()["rows"][0]["variance"] == "50"
    with factory(info={"owner_id": "other"}) as session:
        assert session.scalar(select(KamasEntry)) is None
