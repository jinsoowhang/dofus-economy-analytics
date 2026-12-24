import json
from collections import Counter
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from dofus_touch_economy.app import get_session, get_settings
from dofus_touch_economy.config import Settings
from dofus_touch_economy.models import Item, SalesBulkOperation
from dofus_touch_economy.routers.web import templates
from dofus_touch_economy.schemas import SaleListingCreate
from dofus_touch_economy.services.bulk_sales import (
    BatchRequest,
    BulkSales,
    SaleLine,
    parse_sales_batch,
)
from dofus_touch_economy.services.sales import (
    SELLING_CAP,
    SELLING_CAP_WARNING,
    SaleItemNotFound,
    SaleListingConflict,
    SaleListingNotFound,
)

router = APIRouter(prefix="/sales/operations")
SalesSession = Annotated[Session, Depends(get_session)]
SalesSettings = Annotated[Settings, Depends(get_settings)]


def _service(request: Request, session: Session, settings: Settings) -> BulkSales:
    if request.state.world.key != "dofus-tal-kasha":
        raise HTTPException(404, "Paste sales is available on Tal Kasha.")
    return BulkSales(session, settings.market_context)


def _page(
    request: Request,
    service: BulkSales,
    *,
    batch: BatchRequest | None = None,
    kind: str = "sell",
    pasted: str = "",
    error: str | None = None,
    operation: SalesBulkOperation | None = None,
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "sales_batches.html",
        context={
            "active_tab": "sales",
            "preview": service.preview(batch) if batch else None,
            "batch_json": batch.model_dump_json() if batch else None,
            "active_count": service.sales.active_count(),
            "cap": SELLING_CAP,
            "warning_level": SELLING_CAP_WARNING,
            "pasted": pasted,
            "kind": kind,
            "error": error,
            "operation": operation,
            "details": json.loads(operation.details_json) if operation else None,
            "history": service.history(),
            "last_undoable": service.last_undoable(),
        },
        status_code=422 if error else 200,
    )


def preview_listing_commands(
    request: Request,
    session: Session,
    settings: Settings,
    commands: list[SaleListingCreate],
    *,
    duplicate_uuid: UUID | None = None,
    from_calculator: bool = False,
) -> HTMLResponse:
    service = _service(request, session, settings)
    item_uuids = {command.item_uuid for command in commands}
    names = dict(
        session.execute(select(Item.uuid, Item.display_name).where(Item.uuid.in_(item_uuids))).all()
    )
    if item_uuids - names.keys():
        raise SaleItemNotFound("One or more items are unavailable.")
    quantities = Counter((command.item_uuid, command.asking_price) for command in commands)
    try:
        batch = BatchRequest(
            kind="list",
            duplicate_uuid=duplicate_uuid,
            from_calculator=from_calculator,
            lines=[
                SaleLine(name=names[item_uuid], item_uuid=item_uuid, price=price, quantity=qty)
                for (item_uuid, price), qty in quantities.items()
            ],
        )
    except ValidationError as error:
        return _page(request, service, kind="list", error=error.errors()[0]["msg"])
    return _page(request, service, batch=batch, kind="list")


@router.get("", response_class=HTMLResponse)
def operations_page(
    request: Request,
    session: SalesSession,
    settings: SalesSettings,
    operation: UUID | None = None,
) -> HTMLResponse:
    service = _service(request, session, settings)
    record = None
    if operation is not None:
        record = session.scalar(
            select(SalesBulkOperation).where(SalesBulkOperation.uuid == operation)
        )
        if record is None:
            raise HTTPException(404, "Bulk operation not found.")
    return _page(request, service, operation=record)


@router.post("/preview", response_class=HTMLResponse)
async def preview_operations(
    request: Request, session: SalesSession, settings: SalesSettings
) -> HTMLResponse:
    service = _service(request, session, settings)
    form = await request.form()
    pasted = str(form.get("pasted", ""))
    kind: Literal["sell", "list"] = "list" if form.get("kind") == "list" else "sell"
    try:
        batch = parse_sales_batch(pasted, kind)
    except ValueError as error:
        return _page(request, service, kind=kind, pasted=pasted, error=str(error))
    return _page(request, service, batch=batch, kind=kind, pasted=pasted)


def operation_url(uuid: UUID) -> str:
    return f"/sales/operations?world=dofus-tal-kasha&operation={uuid}"


@router.post("/confirm", response_model=None)
async def confirm_operations(
    request: Request,
    session: SalesSession,
    settings: SalesSettings,
) -> HTMLResponse | RedirectResponse:
    service = _service(request, session, settings)
    form = await request.form()
    batch = None
    try:
        batch = BatchRequest.model_validate_json(str(form.get("batch_json", "")))
        record = service.confirm(batch, str(form.get("preview_token", "")))
    except (ValueError, SaleListingConflict, SaleItemNotFound, SaleListingNotFound) as error:
        return _page(
            request, service, batch=batch, kind=batch.kind if batch else "sell", error=str(error)
        )
    if batch.from_calculator and batch.kind == "list":
        count = sum(line.quantity for line in batch.lines)
        return RedirectResponse(
            f"/sales?world=dofus-tal-kasha&notice=listings-added&count={count}#currently-selling",
            status_code=303,
        )
    return RedirectResponse(operation_url(record.uuid), status_code=303)


@router.post("/{operation_uuid}/undo", response_model=None)
def undo_operation(
    operation_uuid: UUID,
    request: Request,
    session: SalesSession,
    settings: SalesSettings,
) -> HTMLResponse | RedirectResponse:
    service = _service(request, session, settings)
    try:
        service.undo(operation_uuid)
    except SaleListingConflict as error:
        return _page(request, service, error=str(error))
    return RedirectResponse(operation_url(operation_uuid), status_code=303)
