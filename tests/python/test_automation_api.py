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
    assert client.get(f"{API}/listings?status=active", headers=headers).json()["rows"] == []
    assert client.post(f"{API}/sales/bulk", headers=headers, json=command).status_code == 409
    undo_id = confirmed.json()["undo_id"]
    undone = client.post(f"{API}/sales/{undo_id}/undo", headers=headers, json={})
    assert undone.status_code == 200, undone.text
    assert client.get(f"{API}/listings?status=active", headers=headers).json() == before.json()

    with factory() as session:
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

    line = {"name": "Synthetic ring", "quantity": 1, "price": 100}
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
