import json
from dataclasses import asdict
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from dofus_touch_economy.app import get_session, get_settings
from dofus_touch_economy.config import Settings
from dofus_touch_economy.routers.web import templates
from dofus_touch_economy.services.crafting_planner import CraftingPlanner, PlannerInput, PlanStatus

router = APIRouter()
PlannerSession = Annotated[Session, Depends(get_session)]
PlannerSettings = Annotated[Settings, Depends(get_settings)]


def _planner(request: Request, session: Session, settings: Settings) -> CraftingPlanner:
    if request.state.world.key != "dofus-tal-kasha":
        raise HTTPException(status_code=404, detail="Crafting Planner is available on Tal Kasha.")
    return CraftingPlanner(session, settings.market_context, settings.database_path.parent)


def _render(request: Request, **context) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "crafting_planner.html",
        context={"active_tab": "crafting_planner", **context},
        status_code=422 if context.get("error") else 200,
    )


@router.get("/crafting-planner", response_class=HTMLResponse)
def planner_page(
    request: Request, session: PlannerSession, settings: PlannerSettings
) -> HTMLResponse:
    service = _planner(request, session, settings)
    return _render(request, records=service.saved(), values={"resources_only": True})


@router.post("/crafting-planner", response_model=None)
async def generate_plan(
    request: Request, session: PlannerSession, settings: PlannerSettings
) -> HTMLResponse | RedirectResponse:
    service = _planner(request, session, settings)
    form = await request.form()
    values = {
        key: str(form.get(key, ""))
        for key in (
            "profession",
            "current_level",
            "current_xp",
            "target_level",
            "budget",
            "max_per_recipe",
            "include",
            "exclude",
            "owned",
        )
    }
    values["resources_only"] = "resources_only" in form
    try:
        command = PlannerInput.model_validate(
            {
                **values,
                "budget": values["budget"].replace(",", ""),
                "current_xp": values["current_xp"].replace(",", "") or None,
                "target_level": values["target_level"] or None,
                "max_per_recipe": values["max_per_recipe"] or 3,
            }
        )
        plan = service.create(command)
        if form.get("action") == "save":
            if not plan.steps:
                raise ValueError("Generate a plan with at least one eligible craft before saving.")
            record = service.save(plan)
            return RedirectResponse(f"/crafting-planner/{record.uuid}?world=dofus-tal-kasha", 303)
    except ValidationError as error:
        return _render(
            request, records=service.saved(), values=values, error=error.errors()[0]["msg"]
        )
    except ValueError as error:
        return _render(request, records=service.saved(), values=values, error=str(error))
    return _render(request, records=service.saved(), values=values, plan=asdict(plan))


@router.get("/crafting-planner/{plan_uuid}", response_class=HTMLResponse)
def saved_plan(
    plan_uuid: UUID, request: Request, session: PlannerSession, settings: PlannerSettings
) -> HTMLResponse:
    service = _planner(request, session, settings)
    record = service.find(plan_uuid)
    if record is None:
        raise HTTPException(status_code=404, detail="Plan not found.")
    plan = json.loads(record.plan_json)
    return _render(
        request, record=record, plan=plan, historical=not service.current(plan), values={}
    )


@router.post("/crafting-planner/{plan_uuid}/status")
def update_plan_status(
    plan_uuid: UUID,
    request: Request,
    session: PlannerSession,
    settings: PlannerSettings,
    status: Annotated[PlanStatus, Form()],
) -> RedirectResponse:
    service = _planner(request, session, settings)
    record = service.find(plan_uuid)
    if record is None:
        raise HTTPException(status_code=404, detail="Plan not found.")
    service.change_status(record, status)
    return RedirectResponse(f"/crafting-planner/{record.uuid}?world=dofus-tal-kasha", 303)
