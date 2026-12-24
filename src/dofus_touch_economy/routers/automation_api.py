import json
from dataclasses import asdict
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import joinedload, selectinload

from dofus_touch_economy.catalog_scope import active_catalog_item_clause
from dofus_touch_economy.models import Item, Recipe, SaleListing
from dofus_touch_economy.recipe_scope import recipe_dataset_clause
from dofus_touch_economy.repositories.prices import PriceRepository
from dofus_touch_economy.services.automation import (
    WORLD_KEY,
    AutomationCall,
    AutomationDenied,
    authenticate,
)
from dofus_touch_economy.services.bulk_prices import BulkPriceService
from dofus_touch_economy.services.bulk_sales import BatchRequest, BulkSales, SaleLine
from dofus_touch_economy.services.crafting_planner import CraftingPlanner, PlannerInput, PlanStatus
from dofus_touch_economy.services.pricing import unit_price
from dofus_touch_economy.services.recipes import recipe_profession_level
from dofus_touch_economy.services.sales import (
    SaleItemNotFound,
    SaleListingConflict,
    SaleListingNotFound,
)
from dofus_touch_economy.services.workspace_backup import WorkspaceBackupService
from dofus_touch_economy.worlds import DEFAULT_WORLD, find_world, world_settings

api = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)


@api.exception_handler(AutomationDenied)
async def access_error(_request: Request, error: AutomationDenied):
    headers = {}
    if error.status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    if error.status == 429:
        headers["Retry-After"] = "60"
    return JSONResponse({"detail": str(error)}, status_code=error.status, headers=headers)


@api.exception_handler(ValueError)
async def bad_value(_request: Request, error: ValueError):
    return JSONResponse({"detail": str(error)}, status_code=422)


@api.exception_handler(SaleListingConflict)
async def sale_conflict(_request: Request, error: SaleListingConflict):
    return JSONResponse({"detail": str(error)}, status_code=409)


def authorize(scope: str):
    def dependency(request: Request):
        parent = request.state.automation_app
        worlds = request.query_params.getlist("world") + request.headers.getlist("x-economy-world")
        if any(world != WORLD_KEY for world in worlds):
            raise AutomationDenied(403, "Automation tokens are restricted to Tal Kasha.")
        settings = world_settings(parent.state.settings, find_world(WORLD_KEY))
        if not settings.database_path.is_file():
            raise HTTPException(503, "Tal Kasha is not initialized.")
        factory = parent.state.world_session_factories[WORLD_KEY]
        registry = parent.state.world_session_factories[DEFAULT_WORLD.key]
        token_id, owner_id = authenticate(
            factory, registry, request.headers.getlist("authorization")
        )
        endpoint = f"{request.method} {request.url.path}"
        with factory(info={"owner_id": owner_id, "is_admin": False}) as session:
            yield AutomationCall.start(session, token_id, endpoint, scope), settings

    return Depends(dependency)


Read = Annotated[tuple, authorize("read")]
WritePrices = Annotated[tuple, authorize("write:prices")]
WriteSales = Annotated[tuple, authorize("write:sales")]
WriteListings = Annotated[tuple, authorize("write:listings")]
WritePlans = Annotated[tuple, authorize("write:plans")]
Limit = Annotated[int, Query(ge=1, le=500)]
Offset = Annotated[int, Query(ge=0)]


@api.get("/prices")
def prices(access: Read, offset: Offset = 0, limit: Limit = 100):
    call, settings = access
    current = PriceRepository(call.session).latest_valid_for_market(
        settings.market_context, include_estimates=True
    )
    current.sort(key=lambda row: row.item_id)
    return {
        "rows": [
            {
                "item": row.item.display_name,
                "item_uuid": row.item.uuid,
                "price": str(unit_price(row.total_price, row.lot_quantity)),
                "source": row.source,
                "lot_quantity": row.lot_quantity,
                "total_price": row.total_price,
                "observed_at": row.observed_at,
            }
            for row in current[offset : offset + limit]
        ],
        "total": len(current),
    }


@api.get("/listings")
def listings(
    access: Read,
    status: Literal["all", "active", "sold"] = "all",
    offset: Offset = 0,
    limit: Limit = 100,
):
    call, _ = access
    query = select(SaleListing).options(joinedload(SaleListing.item)).order_by(SaleListing.id)
    if status != "all":
        query = query.where(
            SaleListing.date_sold.is_(None)
            if status == "active"
            else SaleListing.date_sold.is_not(None)
        )
    return {
        "rows": [
            {
                "uuid": row.uuid,
                "item": row.item.display_name,
                "item_uuid": row.item.uuid,
                "quantity": row.lot_quantity,
                "price": str(unit_price(row.asking_price, row.lot_quantity))
                if row.asking_price
                else None,
                "total_price": row.asking_price,
                "listed_at": row.selling_started_at,
                "sold_at": row.date_sold,
                "status": "sold" if row.date_sold else "active",
            }
            for row in call.session.scalars(query.offset(offset).limit(limit))
        ]
    }


@api.get("/recipes")
def recipes(access: Read, offset: Offset = 0, limit: Limit = 100):
    call, _ = access
    query = (
        select(Recipe)
        .join(Item, Recipe.crafted_item_id == Item.id)
        .where(recipe_dataset_clause(), active_catalog_item_clause(Item))
        .options(
            joinedload(Recipe.crafted_item),
            joinedload(Recipe.source_record),
            selectinload(Recipe.ingredients),
        )
        .order_by(Recipe.id)
        .offset(offset)
        .limit(limit)
    )
    return {
        "rows": [
            {
                "uuid": row.uuid,
                "item": row.crafted_item.display_name,
                "item_uuid": row.crafted_item.uuid,
                "profession": row.profession,
                "required_level": recipe_profession_level(row),
                "verified_at": row.verified_at,
                "ingredients": [
                    {"item": item.raw_name, "quantity": item.quantity} for item in row.ingredients
                ],
            }
            for row in call.session.scalars(query)
        ]
    }


def _planner(access):
    call, settings = access
    return CraftingPlanner(call.session, settings.market_context, settings.database_path.parent)


@api.get("/plans")
def plans(access: Read, offset: Offset = 0, limit: Limit = 100):
    return {
        "rows": [
            {
                "uuid": row.uuid,
                "status": row.status,
                "created_at": row.created_at,
                "plan": json.loads(row.plan_json),
            }
            for row in _planner(access).saved()[offset : offset + limit]
        ]
    }


@api.get("/export")
def export(access: Read):
    call, settings = access
    result = WorkspaceBackupService(
        call.session, WORLD_KEY, "Tal Kasha", settings.market_context
    ).export()
    filename = f"{WORLD_KEY}-export-{result.backup.exported_at.date()}.zip"
    return Response(
        result.zip(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


class PreviewCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dry_run: bool
    preview_id: UUID | None = None


class PricesCommand(PreviewCommand):
    pasted: str = Field(min_length=1, max_length=250_000)


class SalesCommand(PreviewCommand):
    lines: list[SaleLine] = Field(min_length=1, max_length=500)


class PlanCommand(PreviewCommand):
    plan: PlannerInput


class PlanStatusCommand(PreviewCommand):
    status: PlanStatus


@api.post("/prices/bulk")
def bulk_prices(access: WritePrices, command: PricesCommand):
    call, settings = access
    service = BulkPriceService(call.session, settings.market_context)
    if command.dry_run:
        rows, fingerprint = service.preview(command.pasted)
        return {
            "preview_id": call.finish(preview_hash=fingerprint),
            "rows": [
                {"item": row.item.display_name, "previous": row.previous, "price": row.kamas}
                for row in rows
            ],
        }
    fingerprint = call.consume_preview(command.preview_id)
    try:
        changed = service.save(command.pasted, fingerprint, commit=False)
    except ValueError as error:
        raise AutomationDenied(409, str(error)) from error
    return {"rows_changed": changed, "audit_id": call.finish(changed)}


def _bulk_sales(access, command: SalesCommand, kind: Literal["sell", "list"]):
    call, settings = access
    service = BulkSales(call.session, settings.market_context, commit=False)
    batch = BatchRequest(kind=kind, lines=command.lines)
    if command.dry_run:
        preview = service.preview(batch)
        data = asdict(preview)
        data.pop("token")
        receipt = call.finish(preview_hash=preview.token if preview.can_apply else None)
        return dict(data, preview_id=receipt if preview.can_apply else None)
    fingerprint = call.consume_preview(command.preview_id)
    try:
        operation = service.confirm(batch, fingerprint)
    except (SaleItemNotFound, SaleListingNotFound) as error:
        raise AutomationDenied(409, str(error)) from error
    changed = len(json.loads(operation.details_json)["after"])
    return {"rows_changed": changed, "undo_id": operation.uuid, "audit_id": call.finish(changed)}


@api.post("/sales/bulk")
def mark_sold(access: WriteSales, command: SalesCommand):
    return _bulk_sales(access, command, "sell")


@api.post("/listings/bulk")
def create_listings(access: WriteListings, command: SalesCommand):
    return _bulk_sales(access, command, "list")


def _undo(access, operation_id: UUID, kind: str):
    call, settings = access
    call.lock_write()
    changed = BulkSales(call.session, settings.market_context, commit=False).undo(
        operation_id, kind=kind
    )
    return {"rows_changed": changed, "audit_id": call.finish(changed)}


@api.post("/sales/{operation_id}/undo")
def undo_sale(access: WriteSales, operation_id: UUID):
    return _undo(access, operation_id, "sell")


@api.post("/listings/{operation_id}/undo")
def undo_listing(access: WriteListings, operation_id: UUID):
    return _undo(access, operation_id, "list")


def _plan_fingerprint(data) -> str:
    return sha256(json.dumps(data, default=str, sort_keys=True).encode()).hexdigest()


@api.post("/plans")
def create_plan(access: WritePlans, command: PlanCommand):
    call, _ = access
    service = _planner(access)
    prior = None if command.dry_run else call.consume_preview(command.preview_id)
    plan = service.create(command.plan)
    data = asdict(plan)
    fingerprint = _plan_fingerprint(data)
    if command.dry_run:
        receipt = call.finish(preview_hash=fingerprint if plan.steps else None)
        return {"plan": data, "preview_id": receipt if plan.steps else None}
    if prior != fingerprint or not plan.steps:
        raise AutomationDenied(409, "The plan changed. Preview it again.")
    record = service.save(plan, commit=False)
    return {"uuid": record.uuid, "rows_changed": 1, "audit_id": call.finish(1)}


@api.post("/plans/{plan_id}/status")
def plan_status(access: WritePlans, plan_id: UUID, command: PlanStatusCommand):
    call, _ = access
    prior = None if command.dry_run else call.consume_preview(command.preview_id)
    record = _planner(access).find(plan_id)
    if record is None:
        raise HTTPException(404, "Plan not found.")
    fingerprint = _plan_fingerprint([plan_id, record.status, command.status])
    if command.dry_run:
        return {
            "previous": record.status,
            "status": command.status,
            "preview_id": call.finish(preview_hash=fingerprint),
        }
    if prior != fingerprint:
        raise AutomationDenied(409, "The plan status changed. Preview it again.")
    changed = int(record.status != command.status)
    record.status = command.status
    return {"rows_changed": changed, "audit_id": call.finish(changed)}
