"""Preview and reverse account-scoped Tal Kasha sales batches."""

import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from dofus_touch_economy.catalog_scope import active_catalog_item_clause
from dofus_touch_economy.models import Item, PriceObservation, SaleListing, SalesBulkOperation
from dofus_touch_economy.normalization import normalize_item_name
from dofus_touch_economy.price_confidence import (
    as_utc,
    confidence_of,
    has_conflict,
    observed_unit_price,
    ranked_prices,
)
from dofus_touch_economy.price_sources import TAL_KASHA
from dofus_touch_economy.repositories.prices import PriceRepository
from dofus_touch_economy.repositories.sales import SalesRepository
from dofus_touch_economy.schemas import ListingEvidenceInput, ListingKamas, SaleListingCreate
from dofus_touch_economy.services.listing_evidence import comparable_response, snapshot_response
from dofus_touch_economy.services.sales import (
    SELLING_CAP,
    SaleListingConflict,
    SalesService,
    lock_sales_write,
)

_PASTE = re.compile(r"(.+?)\s*[×x]\s*([0-9]{1,4})\s*@\s*(.+)", re.I)
_KAMAS = re.compile(r"(?:[0-9]{1,15}|[0-9]{1,3}(?:,[0-9]{3}){1,4})")


class SaleLine(ListingEvidenceInput):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=250)
    quantity: int = Field(ge=1, le=1000)
    price: int = Field(ge=1, le=999_999_999_999_999)
    item_uuid: UUID | None = None
    actual_ingredient_prices: dict[UUID, ListingKamas] = Field(default_factory=dict, max_length=8)


class BatchRequest(BaseModel):
    kind: Literal["sell", "list"]
    lines: list[SaleLine] = Field(min_length=1, max_length=500)
    duplicate_uuid: UUID | None = None
    from_calculator: bool = False
    sold_at: AwareDatetime | None = None
    sold_after: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_operation_fields(self):
        now = datetime.now(UTC)
        if self.kind == "list":
            if self.sold_at is not None or self.sold_after is not None:
                raise ValueError("Sale timing is only available for a mark-sold batch.")
        elif any(
            line.lowest_ask is not None or line.roll_label or line.actual_ingredient_prices
            for line in self.lines
        ):
            raise ValueError("Comparable asks, rolls and actual costs are for new listings.")
        if self.sold_at is not None and self.sold_at > now:
            raise ValueError("A sale cannot be recorded in the future.")
        if self.sold_after is not None and self.sold_after > (self.sold_at or now):
            raise ValueError("The start of the sale window must precede the recorded sale.")
        return self


def parse_sales_batch(pasted: str, kind: Literal["sell", "list"]) -> BatchRequest:
    lines = []
    for number, raw in enumerate(pasted.splitlines(), 1):
        raw = raw.strip()
        if not raw:
            continue
        entry, *suffixes = re.split(r"\s+\|\s+(?=[a-z_]+=)", raw)
        additions = {}
        field_names = {"low": "lowest_ask", "roll": "roll_label", "observed_at": "ask_observed_at"}
        for suffix in suffixes:
            key, _, value = suffix.partition("=")
            if key not in field_names or field_names[key] in additions or kind != "list":
                raise ValueError(
                    f"Line {number} accepts optional low, roll and observed_at on listings."
                )
            additions[field_names[key]] = value.strip()
        match = _PASTE.fullmatch(entry)
        parts = match.groups() if match else entry.rsplit(" - ", 2)
        if len(parts) != 3:
            raise ValueError(f"Line {number} must use Item Name ×qty @ price.")
        name, qty, price = (part.strip() for part in parts)
        if not re.fullmatch(r"[0-9]{1,4}", qty) or not _KAMAS.fullmatch(price):
            raise ValueError(f"Line {number} needs a whole quantity and a price in full kamas.")
        lines.append(
            SaleLine(name=name, quantity=int(qty), price=int(price.replace(",", "")), **additions)
        )
    return BatchRequest(kind=kind, lines=lines)


@dataclass(frozen=True)
class BatchRow:
    line: SaleLine
    status: str
    matching: tuple[str, ...] = ()
    item_uuid: UUID | None = None
    unit_cost: Decimal | None = None
    missing: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    margin: Decimal | None = None
    total_margin: Decimal | None = None
    available: int = 0
    cost_snapshot: dict | None = None
    forward_profit_each: Decimal | None = None


@dataclass(frozen=True)
class BatchPreview:
    kind: str
    rows: list[BatchRow]
    active_count: int
    resulting_count: int
    can_apply: bool
    token: str


def _serialize_row(row: BatchRow) -> dict:
    return {**asdict(row), "line": row.line.model_dump(mode="json")}


def _snapshot(listing: SaleListing) -> dict:
    def date(value: datetime | None) -> str | None:
        if value is None:
            return None
        aware = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
        return aware.isoformat()

    return {
        "uuid": str(listing.uuid),
        "item_id": listing.item_id,
        "quantity": listing.lot_quantity,
        "price": listing.asking_price,
        "price_observation_id": listing.price_observation_id,
        "started": date(listing.selling_started_at),
        "sold": date(listing.date_sold),
        "snoozed": date(listing.price_review_snoozed_until),
        "cost": str(listing.recipe_cost_at_sale)
        if listing.recipe_cost_at_sale is not None
        else None,
        "sale_source": listing.sale_source,
        "sale_capture_uuid": str(listing.sale_capture_uuid) if listing.sale_capture_uuid else None,
    }


class BulkSales:
    def __init__(self, session: Session, market: str, *, commit: bool = True) -> None:
        self.session = session
        self.commit = commit
        self.market = market
        self.sales = SalesService(session, market)
        self.repository = SalesRepository(session)

    def history(self) -> list[SalesBulkOperation]:
        return list(
            self.session.scalars(
                select(SalesBulkOperation).order_by(SalesBulkOperation.id.desc()).limit(30)
            )
        )

    def last_undoable(self) -> SalesBulkOperation | None:
        return self.session.scalar(
            select(SalesBulkOperation)
            .where(SalesBulkOperation.undone_at.is_(None))
            .order_by(SalesBulkOperation.id.desc())
            .limit(1)
        )

    def preview(self, request: BatchRequest) -> BatchPreview:
        active_count = self.repository.active_count()
        if request.kind == "sell":
            rows = self._sell_rows(request.lines, request.sold_at)
            resulting = active_count - sum(len(row.matching) for row in rows)
            can_apply = any(row.matching for row in rows)
        else:
            rows = self._list_rows(request)
            resulting = active_count + sum(row.line.quantity for row in rows if row.item_uuid)
            can_apply = resulting <= SELLING_CAP and all(row.item_uuid for row in rows)
        last = self.session.scalar(
            select(SalesBulkOperation).order_by(SalesBulkOperation.id.desc()).limit(1)
        )
        evidence = [
            request.model_dump(mode="json"),
            [_serialize_row(row) for row in rows],
            active_count,
            (last.id, last.undone_at) if last else None,
        ]
        token = hashlib.sha256(
            json.dumps(evidence, default=str, sort_keys=True).encode()
        ).hexdigest()
        return BatchPreview(request.kind, rows, active_count, resulting, can_apply, token)

    def _sell_rows(self, lines: list[SaleLine], sold_at: datetime | None) -> list[BatchRow]:
        matching = defaultdict(list)
        for listing in self.repository.active():
            if listing.lot_quantity == 1 and listing.asking_price is not None:
                key = normalize_item_name(listing.item.display_name), listing.asking_price
                matching[key].append(listing)
        consumed: Counter[tuple[str, int]] = Counter()
        results = []
        for line in lines:
            key = normalize_item_name(line.name), line.price
            listings = matching[key]
            if not listings:
                results.append(BatchRow(line, "Not found"))
            elif len({row.item_id for row in listings}) > 1:
                results.append(BatchRow(line, "Ambiguous name and price"))
            else:
                remaining = list(reversed(listings))[consumed[key] :]
                if len(remaining) < line.quantity:
                    results.append(
                        BatchRow(line, "Quantity exceeds active", available=len(remaining))
                    )
                    continue
                selected = remaining[: line.quantity]
                if sold_at is not None and any(
                    as_utc(row.selling_started_at) > sold_at for row in selected
                ):
                    results.append(BatchRow(line, "Sale predates listing"))
                    continue
                ids = tuple(str(listing.uuid) for listing in selected)
                results.append(BatchRow(line, "Matched", matching=ids, available=len(remaining)))
                consumed[key] += line.quantity
        return results

    def _list_rows(self, request: BatchRequest) -> list[BatchRow]:
        names = {normalize_item_name(line.name) for line in request.lines}
        ids = {line.item_uuid for line in request.lines if line.item_uuid is not None}
        items = list(
            self.session.scalars(
                select(Item).where(
                    active_catalog_item_clause(Item),
                    (Item.uuid.in_(ids) | Item.normalized_name.in_(names)),
                )
            )
        )
        by_name = defaultdict(list)
        for item in items:
            by_name[item.normalized_name].append(item)
        by_uuid = {item.uuid: item for item in items}
        item_ids = {item.id for item in items}
        evidence = self.sales.evidence
        if evidence:
            recipes, quotes = evidence.cost_inputs(item_ids, datetime.now(UTC))
            costs, missing = {}, {}
        else:
            costs, missing = self.sales.review_listing_costs(item_ids)
        last_prices = self.repository.last_sold_prices(item_ids)
        active_prices = defaultdict(set)
        for listing in self.repository.active_for_item_ids(item_ids):
            if listing.asking_price is not None:
                active_prices[listing.item_id].add(listing.asking_price)

        if request.duplicate_uuid is not None:
            original = self.repository.get_by_uuid(request.duplicate_uuid)
            line = request.lines[0]
            if (
                original is None
                or len(request.lines) != 1
                or line.quantity != 1
                or original.asking_price != line.price
                or original.item.uuid != line.item_uuid
            ):
                return [BatchRow(row, "Original listing changed") for row in request.lines]

        resolved = []
        batch_prices = defaultdict(set)
        for line in request.lines:
            if line.item_uuid is not None:
                candidates = [by_uuid[line.item_uuid]] if line.item_uuid in by_uuid else []
            else:
                candidates = by_name[normalize_item_name(line.name)]
            item = candidates[0] if len(candidates) == 1 else None
            if item:
                batch_prices[item.id].add(line.price)
            resolved.append((line, item, len(candidates)))

        rows = []
        for line, item, count in resolved:
            if item is None:
                rows.append(BatchRow(line, "Ambiguous item name" if count else "Not found"))
                continue
            warnings = []
            try:
                snapshot = (
                    evidence.breakdown(recipes.get(item.id), quotes, line.actual_ingredient_prices)
                    if evidence
                    else None
                )
            except ValueError as error:
                rows.append(BatchRow(line, str(error)))
                continue
            if snapshot is not None:
                unit_cost = snapshot["unit_cost"]
                cost = Decimal(unit_cost) if unit_cost is not None else None
                unpriced = tuple(
                    ingredient["item"]
                    for ingredient in snapshot["ingredients"]
                    if ingredient["unit_price"] is None
                )
            else:
                cost, unpriced = costs.get(item.id), missing.get(item.id, ())
            replacement = snapshot["unit_cost"] if snapshot else None
            if evidence and line.lowest_ask and line.actual_ingredient_prices:
                replacement = evidence.breakdown(recipes.get(item.id), quotes, {})["unit_cost"]
            margin = None if cost is None else Decimal(line.price) - cost
            if margin is not None and margin < 0:
                warnings.append("Below craft cost")
            if active_prices[item.id] - {line.price}:
                warnings.append("Already listed at a different price")
            if batch_prices[item.id] - {line.price}:
                warnings.append("Multiple new prices for this item")
            last_price = last_prices.get(item.id)
            if last_price and abs(line.price - last_price) * 2 > last_price:
                warnings.append(f"Over 50% away from the last sale at {last_price:,} kamas")
            rows.append(
                BatchRow(
                    line,
                    "Ready",
                    item_uuid=item.uuid,
                    unit_cost=cost,
                    missing=unpriced,
                    warnings=tuple(warnings),
                    cost_snapshot=snapshot,
                    forward_profit_each=(
                        Decimal(line.lowest_ask) - Decimal(replacement)
                        if line.lowest_ask and replacement is not None
                        else None
                    ),
                    margin=margin,
                    total_margin=None if margin is None else margin * line.quantity,
                )
            )
        return rows

    def confirm(self, request: BatchRequest, token: str) -> SalesBulkOperation:
        lock_sales_write(self.session)
        try:
            preview = self.preview(request)
            if not preview.can_apply or token != preview.token:
                raise SaleListingConflict(
                    "This preview can no longer be applied. Preview the batch again."
                )
            if request.kind == "sell":
                ids = [UUID(value) for row in preview.rows for value in row.matching]
                return self._mark_selected(
                    ids, report=preview.rows, sold_at=request.sold_at, sold_after=request.sold_after
                )
            commands = [
                SaleListingCreate(
                    item_uuid=row.item_uuid,
                    asking_price=row.line.price,
                    **row.line.model_dump(exclude={"item_uuid", "name", "quantity", "price"}),
                )
                for row in preview.rows
                for _ in range(row.line.quantity)
            ]
            listings = self.sales.create_listings_at(
                commands,
                selling_started_at=datetime.now(UTC),
                source="manual",
                capture_uuid=None,
                record_observations=request.duplicate_uuid is None,
            )
            return self._log("list", [], listings, preview.rows)
        except Exception:
            self.session.rollback()
            raise

    def mark_selected(self, listing_uuids: list[UUID]) -> SalesBulkOperation:
        lock_sales_write(self.session)
        try:
            return self._mark_selected(listing_uuids)
        except Exception:
            self.session.rollback()
            raise

    def _mark_selected(
        self,
        listing_uuids: list[UUID],
        *,
        report: list[BatchRow] | None = None,
        sold_at: datetime | None = None,
        sold_after: datetime | None = None,
    ) -> SalesBulkOperation:
        previous = [_snapshot(listing) for listing in self.repository.get_by_uuids(listing_uuids)]
        sale_observations: dict[UUID, PriceObservation] = {}
        listings = self.sales.mark_listings_sold_at(
            listing_uuids,
            sold_at=sold_at or datetime.now(UTC),
            approximate=sold_at is None or sold_after is not None,
            sold_after=sold_after,
            source="bulk_sales",
            capture_uuid=None,
            sale_observations=sale_observations,
        )
        return self._log("sell", previous, listings, report, sale_observations)

    def _log(
        self,
        kind: str,
        previous: list[dict],
        listings: list[SaleListing],
        report: list[BatchRow] | None,
        sale_observations: dict[UUID, PriceObservation] | None = None,
    ) -> SalesBulkOperation:
        self.session.flush()
        self.session.expire_all()
        operation = SalesBulkOperation(
            kind=kind,
            details_json=json.dumps(
                {
                    "before": previous,
                    "after": [_snapshot(listing) for listing in listings],
                    "report": [_serialize_row(row) for row in report or ()],
                    "sale_observation_ids": [row.id for row in (sale_observations or {}).values()],
                    "observations": self._observation_receipt(listings, sale_observations),
                },
                default=str,
            ),
        )
        self.session.add(operation)
        self.session.flush()
        if self.commit:
            self.session.commit()
        return operation

    def _observation_receipt(
        self, listings: list[SaleListing], sales: dict[UUID, PriceObservation] | None
    ) -> list[dict]:
        observations = (
            sales
            if sales is not None
            else {
                listing.uuid: listing.price_observation
                for listing in listings
                if listing.price_observation is not None
            }
        )
        created_ids = {row.id for row in observations.values()}
        groups = (
            PriceRepository(self.session).observations_by_item(
                self.market, {row.item_id for row in observations.values()}
            )
            if self.market == TAL_KASHA
            else {}
        )
        now = datetime.now(UTC)
        selected = {}
        previous = {}
        for item_id, group in groups.items():
            selected[item_id] = ranked_prices(group, now, include_estimates=True)[0]
            previous[item_id] = next(
                iter(
                    ranked_prices(
                        [row for row in group if row.id not in created_ids],
                        now,
                        include_estimates=True,
                    )
                ),
                None,
            )
        evidence = self.sales.evidence
        latest = evidence.latest([row.uuid for row in listings]) if evidence else {}
        receipt = []
        for listing in listings:
            row = observations.get(listing.uuid)
            detail = {
                "listing_uuid": listing.uuid,
                "item_uuid": listing.item.uuid,
                "item": listing.item.display_name,
                "observation_uuid": None,
                "source": None,
                "confidence": None,
                "protected": None,
                "conflict": None,
            }
            event = latest.get(listing.uuid)
            if event is not None:
                detail.update(
                    cost_snapshot=snapshot_response(event.cost_snapshot),
                    comparable_ask=comparable_response(event.comparable_ask, now),
                    roll_label=event.roll_label,
                )
            if row is not None:
                detail.update(observation_uuid=row.uuid, source=row.source)
            if row is not None and row.item_id in selected:
                current = selected[row.item_id]
                protected = current.id != row.id and observed_unit_price(
                    current
                ) != observed_unit_price(row)
                detail.update(
                    **asdict(confidence_of(row, groups[row.item_id], now)),
                    protected=protected,
                    conflict=has_conflict(row, previous[row.item_id]),
                    status="protected"
                    if protected
                    else "current"
                    if current.id == row.id
                    else "recorded",
                )
            receipt.append(detail)
        return receipt

    def undo(self, operation_uuid: UUID, *, kind: str | None = None) -> int:
        lock_sales_write(self.session)
        try:
            operation = self.last_undoable()
            if (
                operation is None
                or operation.uuid != operation_uuid
                or (kind and operation.kind != kind)
            ):
                raise SaleListingConflict("Only the latest bulk operation can be undone.")
            details = json.loads(operation.details_json)
            expected = {row["uuid"]: row for row in details["after"]}
            previous = {row["uuid"]: row for row in details["before"]}
            rows = self.repository.get_by_uuids([UUID(value) for value in expected])
            if len(rows) != len(expected) or any(
                _snapshot(row) != expected[str(row.uuid)] for row in rows
            ):
                raise SaleListingConflict(
                    "A listing changed after the operation. Nothing was undone."
                )
            if self.sales.evidence and any(
                as_utc(row.recorded_at) > as_utc(operation.created_at)
                for row in self.sales.evidence.latest([row.uuid for row in rows]).values()
            ):
                raise SaleListingConflict(
                    "A listing changed after the operation. Nothing was undone."
                )
            self.sales.record_lifecycle(
                rows, "sale_reversed" if operation.kind == "sell" else "listing_reversed"
            )
            undone_at = datetime.now(UTC)
            observations = []
            if operation.kind == "sell":
                self.sales.require_listing_capacity(len(rows))
                observations = list(
                    self.session.scalars(
                        select(PriceObservation).where(
                            PriceObservation.id.in_(details["sale_observation_ids"])
                        )
                    )
                )
                for row in rows:
                    original = previous[str(row.uuid)]
                    row.date_sold = None
                    row.recipe_cost_at_sale = (
                        Decimal(original["cost"]) if original["cost"] is not None else None
                    )
                    row.sale_source = original["sale_source"]
                    row.sale_capture_uuid = (
                        UUID(original["sale_capture_uuid"])
                        if original["sale_capture_uuid"]
                        else None
                    )
            else:
                for row in rows:
                    if row.price_observation is not None:
                        observations.append(row.price_observation)
                    self.session.delete(row)
            for observation in observations:
                if observation.invalidated_at is None:
                    observation.invalidated_at = undone_at
                    observation.invalidation_reason = f"Undid bulk operation {operation.uuid}"
            operation.undone_at = undone_at
            if self.commit:
                self.session.commit()
            return len(rows)
        except Exception:
            self.session.rollback()
            raise
