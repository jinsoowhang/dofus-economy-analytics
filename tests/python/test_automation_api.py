import re
from dataclasses import replace
from datetime import timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_workspace_backup import workspace as workspace_fixture

from dofus_touch_economy.app import create_app
from dofus_touch_economy.models import AutomationAudit, AutomationToken, UserAccount, utc_now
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
        from dofus_touch_economy.models import PriceObservation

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
    monkeypatch.setattr(automation, "RATE_LIMIT", 2)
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
    blocked = client.post(
        f"{API}/listings/bulk",
        headers=headers,
        json={"lines": [{**line, "quantity": 182}], "dry_run": True},
    )
    assert blocked.json()["can_apply"] is False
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
