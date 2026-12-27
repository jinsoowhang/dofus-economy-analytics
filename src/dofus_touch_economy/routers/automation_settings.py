from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from dofus_touch_economy.app import get_session
from dofus_touch_economy.models import AutomationAudit, AutomationToken
from dofus_touch_economy.routers.web import templates
from dofus_touch_economy.services.automation import (
    FORCE_PRICE_SCOPE,
    WORLD_KEY,
    available_scopes,
    create_token,
    revoke_token,
)

router = APIRouter(prefix="/settings/api-tokens", include_in_schema=False)
TokenSession = Annotated[Session, Depends(get_session)]


def _page(request: Request, session: Session, *, created: str | None = None):
    tokens = session.scalars(
        select(AutomationToken).order_by(AutomationToken.created_at.desc())
    ).all()
    audits = session.execute(
        select(AutomationAudit, AutomationToken.name)
        .join(AutomationToken)
        .order_by(AutomationAudit.occurred_at.desc())
        .limit(50)
    ).all()
    return templates.TemplateResponse(
        request,
        "api_tokens.html",
        context={
            "active_tab": "api_tokens",
            "tokens": tokens,
            "audits": audits,
            "scopes": available_scopes(session.owner_id),
            "force_price_scope": FORCE_PRICE_SCOPE,
            "created": created,
        },
    )


def _require_google(request: Request):
    if not request.app.state.settings.accounts_enabled or request.state.world.key != WORLD_KEY:
        raise HTTPException(404, "API tokens are available on hosted Tal Kasha.")


@router.get("")
def token_page(request: Request, session: TokenSession):
    _require_google(request)
    return _page(request, session)


@router.post("")
def new_token(
    request: Request,
    session: TokenSession,
    name: Annotated[str, Form(min_length=1, max_length=80)],
    scopes: Annotated[list[str], Form()],
    days: Annotated[int, Form(ge=1, le=365)] = 90,
):
    _require_google(request)
    name = name.strip()
    if not name or not scopes or set(scopes) - set(available_scopes(session.owner_id)):
        raise HTTPException(422, "Choose a name and one or more valid scopes.")
    return _page(request, session, created=create_token(session, name, scopes, days))


@router.post("/{token_id}/revoke")
def revoke(request: Request, session: TokenSession, token_id: UUID):
    _require_google(request)
    if not revoke_token(session, token_id):
        raise HTTPException(404, "Token not found.")
    return RedirectResponse(f"/settings/api-tokens?world={WORLD_KEY}", status_code=303)
