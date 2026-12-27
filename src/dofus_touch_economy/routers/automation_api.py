import json
from dataclasses import asdict
from decimal import Decimal
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import case, select
from sqlalchemy.orm import joinedload, selectinload

from dofus_touch_economy.catalog_scope import active_catalog_item_clause
from dofus_touch_economy.models import Item, PriceObservation, Recipe, SaleListing, utc_now
from dofus_touch_economy.normalization import normalize_item_name
from dofus_touch_economy.price_confidence import (
    PriceSource,
    as_utc,
    confidence_of,
    has_conflict,
    preceding_price,
    ranked_prices,
)
from dofus_touch_economy.recipe_scope import recipe_dataset_clause
from dofus_touch_economy.repositories.prices import PriceRepository
from dofus_touch_economy.schemas import SalePriceUpdate
from dofus_touch_economy.services.automation import (
    WORLD_KEY,
    AutomationCall,
    AutomationDenied,
    authenticate,
)
from dofus_touch_economy.services.bulk_prices import BulkPriceService, PriceChange
from dofus_touch_economy.services.bulk_reprice import preview_reprices
from dofus_touch_economy.services.bulk_sales import (
    BatchRequest,
    BulkSales,
    SaleLine,
    parse_sales_batch,
)
from dofus_touch_economy.services.bulk_withdraw import preview_withdrawals
from dofus_touch_economy.services.craftable_confidence import (
    CraftableConfidence,
    confidence_for_items,
    craftable_confidences,
    recipe_confidence_inputs,
)
from dofus_touch_economy.services.crafting_planner import CraftingPlanner, PlannerInput, PlanStatus
from dofus_touch_economy.services.inventory_reconcile import (
    InventoryLine,
    parse_inventory,
    reconcile_inventory,
)
from dofus_touch_economy.services.kamas import KamasTracker
from dofus_touch_economy.services.listing_evidence import (
    ListingEvidence,
    comparable_response,
    snapshot_response,
)
from dofus_touch_economy.services.price_alerts import stale_prices
from dofus_touch_economy.services.price_quality import latest_conflict, recipe_costs, reprice_queue
from dofus_touch_economy.services.pricing import unit_price
from dofus_touch_economy.services.profit_analytics import price_tests, profit_report
from dofus_touch_economy.services.recipes import recipe_profession_level
from dofus_touch_economy.services.restock import restock_details
from dofus_touch_economy.services.sales import (
    SaleItemNotFound,
    SaleListingConflict,
    SaleListingNotFound,
    SalesService,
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
WriteKamas = Annotated[tuple, authorize("write:kamas")]
Limit = Annotated[int, Query(ge=1, le=500)]
Offset = Annotated[int, Query(ge=0)]
ItemSearch = Annotated[str | None, Query(min_length=1, max_length=250)]


def _price_row(row: PriceObservation, group: list[PriceObservation], now):
    return {
        "observation_uuid": row.uuid,
        "price": str(unit_price(row.total_price, row.lot_quantity)),
        "source": row.source,
        "lot_quantity": row.lot_quantity,
        "total_price": row.total_price,
        "observed_at": as_utc(row.observed_at),
        "forced": row.override_audit_id is not None,
        **asdict(confidence_of(row, group, now)),
    }


@api.get("/prices")
def prices(access: Read, offset: Offset = 0, limit: Limit = 100, search: ItemSearch = None):
    call, settings = access
    now = utc_now()
    item_ids = None
    if search is not None:
        name = normalize_item_name(search)
        item_ids = set(
            call.session.scalars(
                select(Item.id).where(Item.normalized_name.contains(name, autoescape=True))
            )
        )
    groups = PriceRepository(call.session).observations_by_item(settings.market_context, item_ids)
    rows = []
    for item_id in sorted(groups)[offset : offset + limit]:
        group = groups[item_id]
        row = ranked_prices(group, now, include_estimates=True)[0]
        conflict = latest_conflict(group)
        rows.append(
            {
                "item": row.item.display_name,
                "item_uuid": row.item.uuid,
                **_price_row(row, group, now),
                "conflict": conflict is not None,
                "conflicting_observation_uuid": conflict.uuid if conflict is not None else None,
            }
        )
    return {"rows": rows, "total": len(groups)}


@api.get("/prices/stale")
def price_alerts(
    access: Read,
    ingredient_days: Annotated[int, Query(ge=1, le=365)] = 7,
    equipment_hours: Annotated[int, Query(ge=1, le=8760)] = 24,
    offset: Offset = 0,
    limit: Limit = 100,
):
    call, settings = access
    rows = stale_prices(call.session, settings.market_context, ingredient_days, equipment_hours)
    return {"rows": rows[offset : offset + limit], "total": len(rows)}


@api.get("/prices/reprice-queue")
def price_queue(access: Read, offset: Offset = 0, limit: Limit = 100):
    call, settings = access
    entries = reprice_queue(call.session, settings.market_context, utc_now())
    rows = []
    for entry in entries[offset : offset + limit]:
        row = asdict(entry)
        row.update(row.pop("confidence"))
        for key in ("price", "value_at_stake", "priority"):
            row[key] = str(row[key])
        rows.append(row)
    return {"rows": rows, "total": len(entries)}


@api.get("/prices/{item_uuid}/history")
def price_history(item_uuid: UUID, access: Read, offset: Offset = 0, limit: Limit = 100):
    call, settings = access
    item = call.session.scalar(select(Item).where(Item.uuid == item_uuid))
    if item is None:
        raise HTTPException(404, "Item not found.")
    now = utc_now()
    rows = (
        PriceRepository(call.session)
        .observations_by_item(settings.market_context, {item.id}, include_invalidated=True)
        .get(item.id, [])
    )
    active = [row for row in rows if row.invalidated_at is None]
    selected = next(iter(ranked_prices(active, now, include_estimates=True)), None)
    rows.sort(key=lambda row: (as_utc(row.recorded_at), row.id), reverse=True)
    return {
        "rows": [
            {
                **_price_row(row, active, now),
                "current": row is selected,
                "invalidated": row.invalidated_at is not None,
                "conflict": has_conflict(row, preceding_price(row, rows)),
            }
            for row in rows[offset : offset + limit]
        ],
        "total": len(rows),
    }


@api.get("/listings")
def listings(
    access: Read,
    status: Literal["all", "active", "sold"] = "all",
    offset: Offset = 0,
    limit: Limit = 100,
    item: ItemSearch = None,
):
    call, settings = access
    query = select(SaleListing).options(joinedload(SaleListing.item)).order_by(SaleListing.id)
    if item is not None:
        query = query.join(SaleListing.item).where(
            Item.normalized_name.contains(normalize_item_name(item), autoescape=True)
        )
    if status != "all":
        query = query.where(
            SaleListing.date_sold.is_(None)
            if status == "active"
            else SaleListing.date_sold.is_not(None)
        )
    records = list(call.session.scalars(query.offset(offset).limit(limit)))
    active_items = {row.item_id for row in records if row.date_sold is None}
    current_recipes = list(
        call.session.scalars(
            select(Recipe)
            .where(Recipe.crafted_item_id.in_(active_items), recipe_dataset_clause())
            .options(selectinload(Recipe.ingredients))
            .order_by(Recipe.id)
        )
    )
    costs = recipe_costs(call.session, settings.market_context, current_recipes, utc_now())
    now = utc_now()
    evidence = ListingEvidence(call.session)
    latest = evidence.latest([row.uuid for row in records])
    comparables = evidence.latest_comparables(latest)
    rows = []
    for row in records:
        event = latest.get(row.uuid)
        ask = comparables.get(row.uuid)
        cost = costs.get(row.item_id) if row.date_sold is None else None
        estimate = (
            unit_price(row.asking_price, row.lot_quantity) - cost.recipe_cost
            if cost is not None and cost.recipe_cost is not None and row.asking_price is not None
            else None
        )
        forward = (
            ask.asking_price - cost.recipe_cost
            if ask and cost and cost.recipe_cost is not None
            else None
        )
        realized = (
            unit_price(row.asking_price, row.lot_quantity) - row.recipe_cost_at_sale
            if row.date_sold
            and row.asking_price is not None
            and row.recipe_cost_at_sale is not None
            else None
        )
        rows.append(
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
                "cost_confidence": _cost_response(cost),
                "estimated_profit_each": str(estimate) if estimate is not None else None,
                "forward_profit_each": str(forward) if forward is not None else None,
                "realized_profit_each": str(realized) if realized is not None else None,
                "roll_label": event.roll_label if event else None,
                "comparable_ask": comparable_response(ask, now),
                "cost_snapshot": snapshot_response(event.cost_snapshot if event else None),
                "sale_time_approximate": bool(event and event.approximate_since),
                "sold_after": as_utc(event.approximate_since)
                if event and event.approximate_since
                else None,
            }
        )
    return {"rows": rows}


@api.get("/listing-events")
def listing_events(
    access: Read, listing_uuid: UUID | None = None, offset: Offset = 0, limit: Limit = 100
):
    call, _ = access
    now = utc_now()
    return {
        "rows": [
            {
                "id": event.id,
                "listing_uuid": event.listing_uuid,
                "item_uuid": item_uuid,
                "kind": event.kind,
                "listed_at": as_utc(event.original_listed_at),
                "occurred_at": as_utc(event.occurred_at),
                "recorded_at": as_utc(event.recorded_at),
                "approximate_since": as_utc(event.approximate_since)
                if event.approximate_since
                else None,
                "previous_price": event.previous_price,
                "price": event.asking_price,
                "roll_label": event.roll_label,
                "comparable_ask": comparable_response(event.comparable_ask, now),
                "cost_snapshot": snapshot_response(event.cost_snapshot),
            }
            for event, item_uuid in ListingEvidence(call.session).events(
                listing_uuid, offset, limit
            )
        ]
    }


def _cost_response(cost):
    if cost is None:
        return None
    return {
        **asdict(cost),
        "recipe_cost": str(cost.recipe_cost) if cost.recipe_cost is not None else None,
    }


@api.get("/recipes")
def recipes(access: Read, offset: Offset = 0, limit: Limit = 100, search: ItemSearch = None):
    call, settings = access
    query = (
        select(Recipe)
        .join(Item, Recipe.crafted_item_id == Item.id)
        .where(recipe_dataset_clause(), active_catalog_item_clause(Item))
        .options(
            joinedload(Recipe.crafted_item),
            joinedload(Recipe.source_record),
            selectinload(Recipe.ingredients),
        )
    )
    if search is not None:
        name = normalize_item_name(search)
        query = query.where(Item.normalized_name.contains(name, autoescape=True)).order_by(
            case((Item.normalized_name == name, 0), else_=1)
        )
    records = list(call.session.scalars(query.order_by(Recipe.id).offset(offset).limit(limit)))
    now = utc_now()
    groups = recipe_confidence_inputs(call.session, records)
    costs = recipe_costs(call.session, settings.market_context, records, now, groups=groups)
    confidence = craftable_confidences(records, groups, now)
    return {
        "rows": [
            {
                "uuid": row.uuid,
                "item": row.crafted_item.display_name,
                "item_uuid": row.crafted_item.uuid,
                "profession": row.profession,
                "required_level": recipe_profession_level(row),
                "verified_at": row.verified_at,
                "cost_confidence": _cost_response(costs[row.crafted_item_id]),
                **asdict(confidence[row.crafted_item.uuid]),
                "ingredients": [
                    {"item": item.raw_name, "quantity": item.quantity} for item in row.ingredients
                ],
            }
            for row in records
        ]
    }


def _ranked_rows(rows, confidence: dict[UUID, CraftableConfidence]) -> list[dict]:
    output = []
    for row in rows:
        data = {
            key: str(value) if isinstance(value, Decimal) else value
            for key, value in asdict(row).items()
        }
        score = confidence.get(row.item_uuid)
        data.update(
            asdict(score)
            if score is not None
            else {
                "overall_confidence": None,
                "band": None,
                "tier": None,
                "equipment_confidence": None,
                "ingredient_confidence": None,
                "weakest_inputs": [],
                "missing_inputs": [],
                "stale_inputs": [],
                "top_recheck_gain": None,
            }
        )
        output.append(data)
    return output


@api.get("/restock")
def restock(access: Read, offset: Offset = 0, limit: Limit = 100):
    call, settings = access
    items = [
        row
        for row in SalesService(call.session, settings.market_context).out_of_stock(
            ZoneInfo("America/Los_Angeles")
        )
        if row.is_craftable
    ]
    page = items[offset : offset + limit]
    confidence = confidence_for_items(
        call.session, settings.market_context, [row.item_uuid for row in page]
    )
    details, buy_list = restock_details(call.session, page)
    rows = [
        {**row, **detail}
        for row, detail in zip(_ranked_rows(page, confidence), details, strict=True)
    ]
    return {"rows": rows, "total": len(items), "buy_list": buy_list}


@api.get("/rankings")
def rankings(access: Read, offset: Offset = 0, limit: Limit = 100):
    call, settings = access
    items = SalesService(call.session, settings.market_context).best_sellers().items
    page = items[offset : offset + limit]
    confidence = confidence_for_items(
        call.session, settings.market_context, [row.item_uuid for row in page if row.is_craftable]
    )
    return {"rows": _ranked_rows(page, confidence), "total": len(items)}


@api.get("/analytics/profit")
def profit_analytics(access: Read):
    call, _ = access
    return profit_report(call.session)


@api.get("/analytics/price-tests")
def price_test_analytics(access: Read, item_uuid: UUID):
    call, _ = access
    return {"item_uuid": item_uuid, "rows": price_tests(call.session, item_uuid)}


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


class PriceLine(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=250, pattern=r"^[^\r\n]+$")
    price: int = Field(gt=0, le=2**63 - 1)
    source: PriceSource | None = None


class PricesCommand(PreviewCommand):
    pasted: str | None = Field(default=None, min_length=1, max_length=250_000)
    lines: list[PriceLine] | None = Field(default=None, min_length=1, max_length=500)
    source: PriceSource = "manual"
    force: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def one_input(self):
        if (self.pasted is None) == (self.lines is None):
            raise ValueError("Supply either pasted prices or structured lines.")
        return self


class ListingBatchCommand(PreviewCommand):
    lines: list[SaleLine] | None = Field(default=None, min_length=1, max_length=500)
    pasted: str | None = Field(default=None, min_length=1, max_length=40_000)

    @model_validator(mode="after")
    def one_input(self):
        if (self.pasted is None) == (self.lines is None):
            raise ValueError("Supply either pasted sales/listings or structured lines.")
        return self


class InventoryCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lines: list[InventoryLine] | None = Field(default=None, max_length=500)
    pasted: str | None = Field(default=None, min_length=1, max_length=40_000)

    @model_validator(mode="after")
    def one_input(self):
        if (self.pasted is None) == (self.lines is None):
            raise ValueError("Supply either pasted inventory counts or structured lines.")
        return self


@api.post("/inventory/reconcile")
def inventory_reconcile(access: Read, command: InventoryCommand):
    call, _ = access
    lines = parse_inventory(command.pasted) if command.pasted is not None else command.lines
    return reconcile_inventory(call.session, lines)


class KamasCommand(PreviewCommand):
    dry_run: bool = True
    before: int = Field(ge=0, le=2**63 - 1)
    after: int = Field(ge=0, le=2**63 - 1)
    note: str = Field(default="", max_length=2000)
    batch: UUID


@api.get("/kamas")
def kamas_history(access: Read, offset: Offset = 0, limit: Limit = 100):
    call, settings = access
    return {"rows": KamasTracker(call.session, settings.market_context).history(offset, limit)}


@api.post("/kamas")
def record_kamas(access: WriteKamas, command: KamasCommand):
    call, settings = access
    tracker = KamasTracker(call.session, settings.market_context)
    prior = None if command.dry_run else call.consume_preview(command.preview_id)
    plan = tracker.batch(command.batch)
    if plan is None:
        raise HTTPException(404, "Crafting batch not found.")
    if tracker.exists(command.batch):
        raise AutomationDenied(409, "This batch already has a balance entry.")
    details = tracker.details(plan, command.before, command.after)
    inputs = command.model_dump(mode="json", exclude={"dry_run", "preview_id"})
    fingerprint = _plan_fingerprint([inputs, details])
    if command.dry_run:
        return {**inputs, **details, "preview_id": call.finish(preview_hash=fingerprint)}
    if prior != fingerprint:
        raise AutomationDenied(409, "The balance entry changed. Preview it again.")
    row = tracker.save(command.batch, command.before, command.after, command.note, details)
    response = tracker.response(row)
    return {**response, "rows_changed": 1, "audit_id": call.finish(1)}


class SalesCommand(ListingBatchCommand):
    sold_at: AwareDatetime | None = None
    sold_after: AwareDatetime | None = None


class RepriceCommand(PreviewCommand, SalePriceUpdate):
    pass


class PlanCommand(PreviewCommand):
    plan: PlannerInput


class PlanStatusCommand(PreviewCommand):
    status: PlanStatus


def _price_change(row: PriceChange):
    return {
        "item": row.item.display_name,
        "item_uuid": row.item.uuid,
        "observation_uuid": row.observation_uuid,
        "previous": row.previous,
        "price": row.kamas,
        "source": row.source,
        "status": "protected" if row.protected else "current",
        "protected": row.protected,
        "conflict": row.conflict,
        "forced": row.forced,
        **(asdict(row.assessment) if row.assessment else {}),
    }


@api.post("/prices/bulk")
def bulk_prices(access: WritePrices, command: PricesCommand):
    call, settings = access
    if command.force:
        call.require_price_override()
    override_audit_id = call.audit_id if command.force else None
    service = BulkPriceService(call.session, settings.market_context)
    lines = command.lines or []
    pasted = command.pasted or "\n".join(f"{line.name} - {line.price}" for line in lines)
    sources = {normalize_item_name(line.name): line.source for line in lines if line.source}
    if command.dry_run:
        rows, fingerprint = service.preview(
            pasted, source=command.source, sources=sources, override_audit_id=override_audit_id
        )
        return {
            "preview_id": call.finish(preview_hash=fingerprint),
            "rows": [_price_change(row) for row in rows],
        }
    fingerprint = call.consume_preview(command.preview_id)
    try:
        rows = service.apply(
            pasted,
            fingerprint,
            commit=False,
            source=command.source,
            sources=sources,
            override_audit_id=override_audit_id,
        )
    except ValueError as error:
        raise AutomationDenied(409, str(error)) from error
    return {
        "rows_changed": len(rows),
        "audit_id": call.finish(len(rows)),
        "rows": [_price_change(row) for row in rows],
    }


def _bulk_sales(access, command: SalesCommand, kind: Literal["sell", "list"]):
    call, settings = access
    service = BulkSales(call.session, settings.market_context, commit=False)
    lines = (
        parse_sales_batch(command.pasted, kind).lines
        if command.pasted is not None
        else command.lines
    )
    batch = BatchRequest(
        kind=kind, lines=lines, sold_at=command.sold_at, sold_after=command.sold_after
    )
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
    details = json.loads(operation.details_json)
    changed = len(details["after"])
    return {
        "rows_changed": changed,
        "undo_id": operation.uuid,
        "audit_id": call.finish(changed),
        "rows": details["observations"],
    }


@api.post("/sales/bulk")
def mark_sold(access: WriteSales, command: SalesCommand):
    return _bulk_sales(access, command, "sell")


@api.post("/listings/bulk")
def create_listings(access: WriteListings, command: SalesCommand):
    return _bulk_sales(access, command, "list")


@api.post("/listings/reprice/bulk")
def bulk_reprice(access: WriteListings, command: ListingBatchCommand):
    call, settings = access
    prior = None if command.dry_run else call.consume_preview(command.preview_id)
    lines = (
        parse_sales_batch(command.pasted, "list").lines
        if command.pasted is not None
        else command.lines
    )
    preview = preview_reprices(call.session, lines)
    if command.dry_run:
        receipt = call.finish(preview_hash=preview.fingerprint if preview.changes else None)
        return {
            "rows": preview.rows,
            "can_apply": bool(preview.changes),
            "preview_id": receipt if preview.changes else None,
        }
    if prior != preview.fingerprint or not preview.changes:
        raise AutomationDenied(409, "The listings changed. Preview the bulk reprice again.")
    SalesService(call.session, settings.market_context).reprice_selected(preview.changes)
    changed = len(preview.changes)
    return {"rows": preview.rows, "rows_changed": changed, "audit_id": call.finish(changed)}


@api.post("/listings/withdraw/bulk")
def bulk_withdraw(access: WriteListings, command: ListingBatchCommand):
    call, settings = access
    prior = None if command.dry_run else call.consume_preview(command.preview_id)
    lines = (
        parse_sales_batch(command.pasted, "list").lines
        if command.pasted is not None
        else command.lines
    )
    rows, listing_ids, events = preview_withdrawals(call.session, lines)
    fingerprint = _plan_fingerprint([rows, events])
    if command.dry_run:
        receipt = call.finish(preview_hash=fingerprint if listing_ids else None)
        return {
            "rows": rows,
            "can_apply": bool(listing_ids),
            "preview_id": receipt if listing_ids else None,
        }
    if prior != fingerprint or not listing_ids:
        raise AutomationDenied(409, "The listings changed. Preview the bulk withdrawal again.")
    SalesService(call.session, settings.market_context).delete_active_many(
        listing_ids, commit=False
    )
    changed = len(listing_ids)
    return {"rows": rows, "rows_changed": changed, "audit_id": call.finish(changed)}


@api.post("/listings/{listing_uuid}/reprice")
def reprice_listing(access: WriteListings, listing_uuid: UUID, command: RepriceCommand):
    call, settings = access
    prior = None if command.dry_run else call.consume_preview(command.preview_id)
    service = SalesService(call.session, settings.market_context)
    try:
        listing = service.reprice_candidates(listing_uuid)[0]
    except SaleListingNotFound as error:
        raise AutomationDenied(404, "Listing not found.") from error
    event = ListingEvidence(call.session).latest([listing_uuid]).get(listing_uuid)
    values = command.model_dump(mode="json", exclude={"dry_run", "preview_id"})
    fingerprint = _plan_fingerprint(
        [
            listing_uuid,
            listing.asking_price,
            listing.price_observation_id,
            event.id if event else None,
            values,
        ]
    )
    if command.dry_run:
        return {
            "listing_uuid": listing_uuid,
            "previous_price": listing.asking_price,
            **values,
            "preview_id": call.finish(preview_hash=fingerprint),
        }
    if prior != fingerprint:
        raise AutomationDenied(409, "The listing changed. Preview the reprice again.")
    service.update_price(listing_uuid, command, commit=False)
    return {"listing_uuid": listing_uuid, "rows_changed": 1, "audit_id": call.finish(1)}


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
