import csv
import io
import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from dofus_touch_economy.backup_schema import (
    MAX_BACKUP_BYTES,
    BackupItem,
    BackupListing,
    BackupPlan,
    BackupPrice,
    WorkspaceBackup,
)
from dofus_touch_economy.models import (
    CraftingPlan,
    Item,
    PriceObservation,
    Recipe,
    RecipeIngredient,
    SaleListing,
    utc_now,
)
from dofus_touch_economy.price_sources import (
    MANUAL_PRICE_SOURCES,
    estimated_price_clause,
)
from dofus_touch_economy.recipe_scope import recipe_dataset_clause
from dofus_touch_economy.repositories.prices import PriceRepository
from dofus_touch_economy.services.pricing import unit_price
from dofus_touch_economy.services.sales import lock_sales_write

BackupTable = Literal["prices", "listings", "sales", "plans"]
TABLES = {
    "prices": ("item", "price", "source", "server", "date_observed"),
    "listings": ("item", "qty", "price_each", "listed_date", "status"),
    "sales": ("item", "qty", "price_each", "sold_date"),
    "plans": ("profession", "start_level", "end_level", "status", "recipes", "shopping_list"),
}
JSON_NAME = "backup.json"


def _begin_read(session: Session) -> None:
    connection = session.connection()
    if not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql("BEGIN")


def _read_record(schema, record, **overrides):
    return schema(
        **{
            key: overrides[key] if key in overrides else getattr(record, key)
            for key in schema.model_fields
        }
    )


def _price(row: PriceObservation, item_uuid: UUID) -> BackupPrice:
    return _read_record(BackupPrice, row, item_uuid=item_uuid)


def _listing(row: SaleListing, item_uuid: UUID, price_uuid: UUID | None) -> BackupListing:
    return _read_record(BackupListing, row, item_uuid=item_uuid, price_uuid=price_uuid)


def _plan(row: CraftingPlan) -> BackupPlan:
    return _read_record(BackupPlan, row, plan=json.loads(row.plan_json))


def _safe_csv_value(value):
    if isinstance(value, str) and (
        value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))
    ):
        return "'" + value
    return value


def _csv_bytes(table: BackupTable, rows: list[tuple]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(TABLES[table])
    writer.writerows(tuple(_safe_csv_value(value) for value in row) for row in rows)
    return output.getvalue().encode("utf-8")


@dataclass
class Export:
    backup: WorkspaceBackup
    current_prices: list[BackupPrice]
    server: str

    def csv(self, table: BackupTable) -> bytes:
        names = {item.uuid: item.name for item in self.backup.items}
        if table == "prices":
            rows = [
                (
                    names[row.item_uuid],
                    unit_price(row.total_price, row.lot_quantity),
                    row.source,
                    self.server,
                    row.observed_at.isoformat(),
                )
                for row in self.current_prices
            ]
        elif table == "plans":
            rows = [
                (
                    row.profession,
                    row.plan["steps"][0]["level_before"] if row.plan["steps"] else None,
                    row.plan["end_level"],
                    row.status,
                    json.dumps(row.plan["steps"], ensure_ascii=False),
                    row.plan["shopping_list"],
                )
                for row in self.backup.plans
            ]
        else:
            rows = [
                (
                    names[row.item_uuid],
                    row.lot_quantity,
                    unit_price(row.asking_price, row.lot_quantity) if row.asking_price else None,
                    *(
                        (row.selling_started_at.isoformat(), "active")
                        if row.date_sold is None
                        else (row.date_sold.isoformat(),)
                    ),
                )
                for row in self.backup.listings
                if (table == "sales") == (row.date_sold is not None)
            ]
        return _csv_bytes(table, rows)

    def zip(self) -> bytes:
        output = io.BytesIO()
        with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
            for table in TABLES:
                archive.writestr(f"{table}.csv", self.csv(table))
            archive.writestr(JSON_NAME, self.backup.model_dump_json())
        return output.getvalue()


def read_backup(content: bytes, workspace: str) -> WorkspaceBackup:
    if len(content) > MAX_BACKUP_BYTES:
        raise ValueError("The backup exceeds the 16 MiB upload limit.")
    if content.startswith(b"PK"):
        try:
            with ZipFile(io.BytesIO(content)) as archive:
                entries = [entry for entry in archive.infolist() if entry.filename == JSON_NAME]
                if len(entries) != 1 or entries[0].file_size > MAX_BACKUP_BYTES:
                    raise ValueError("The ZIP must contain one backup.json under 16 MiB.")
                with archive.open(entries[0]) as file:
                    content = file.read(MAX_BACKUP_BYTES + 1)
        except (BadZipFile, RuntimeError, NotImplementedError) as error:
            raise ValueError("The backup ZIP could not be read.") from error
    if len(content) > MAX_BACKUP_BYTES:
        raise ValueError("The backup JSON exceeds the 16 MiB limit.")
    backup = WorkspaceBackup.model_validate_json(content)
    if backup.workspace != workspace:
        raise ValueError("This backup belongs to a different workspace.")
    return backup


@dataclass
class RestorePreview:
    counts: dict[str, dict[str, int]] = field(
        default_factory=lambda: {
            table: dict.fromkeys(("new", "changed", "unchanged", "protected"), 0)
            for table in TABLES
        }
    )
    changes: list[tuple[str, str, str]] = field(default_factory=list)
    writes: list[tuple[object, dict]] = field(default_factory=list)
    compared: list[object] = field(default_factory=list)

    def add(self, table, status, label, detail="", *, existing=None, record=None, values=None):
        self.counts[table][status] += 1
        if existing is not None:
            self.compared.append(existing.model_dump(mode="json"))
        if status != "unchanged":
            self.changes.append((table, label, detail))
        if values is not None:
            self.writes.append((record, values))

    def fingerprint(self) -> str:
        state = json.dumps([self.counts, self.changes, self.compared], sort_keys=True)
        return sha256(state.encode()).hexdigest()


class WorkspaceBackupService:
    def __init__(self, session: Session, workspace: str, server: str, market_context: str):
        self.session = session
        self.workspace = workspace
        self.server = server
        self.market_context = market_context

    def _prices(self):
        return select(PriceObservation).where(
            PriceObservation.market_context == self.market_context,
            PriceObservation.contributor_id == self.session.owner_id,
        )

    def export(self, now: datetime | None = None) -> Export:
        _begin_read(self.session)
        price_rows = list(
            self.session.scalars(
                self._prices()
                .options(joinedload(PriceObservation.item))
                .order_by(PriceObservation.id)
            )
        )
        prices = [_price(row, row.item.uuid) for row in price_rows]
        price_uuids = {row.id: row.uuid for row in price_rows}
        listings = list(
            self.session.scalars(
                select(SaleListing).options(joinedload(SaleListing.item)).order_by(SaleListing.id)
            )
        )
        items = {row.item.uuid: row.item for row in (*price_rows, *listings)}
        ingredient_ids = set(
            self.session.scalars(
                select(RecipeIngredient.item_id)
                .join(Recipe)
                .where(RecipeIngredient.item_id.is_not(None), recipe_dataset_clause())
                .distinct()
            )
        )
        current = PriceRepository(self.session).latest_valid_for_market(
            self.market_context, ingredient_ids, contributor_id=self.session.owner_id
        )
        prices_by_uuid = {row.uuid: row for row in prices}
        return Export(
            WorkspaceBackup(
                workspace=self.workspace,
                exported_at=now or utc_now(),
                items=[
                    _read_record(BackupItem, item, name=item.display_name)
                    for item in items.values()
                ],
                prices=prices,
                listings=[
                    _listing(row, row.item.uuid, price_uuids.get(row.price_observation_id))
                    for row in listings
                ],
                plans=[
                    _plan(row)
                    for row in self.session.scalars(select(CraftingPlan).order_by(CraftingPlan.id))
                ],
            ),
            sorted(
                (prices_by_uuid[row.uuid] for row in current),
                key=lambda row: items[row.item_uuid].display_name.casefold(),
            ),
            self.server,
        )

    def preview(self, backup: WorkspaceBackup, *, replace_prices: bool) -> RestorePreview:
        _begin_read(self.session)
        result = RestorePreview()
        catalog = list(self.session.scalars(select(Item)))
        by_uuid = {item.uuid: item for item in catalog}
        by_name = {(item.normalized_name, item.identity_category): item for item in catalog}
        items = {
            ref.uuid: by_uuid.get(ref.uuid)
            or by_name.get((ref.normalized_name, ref.identity_category))
            for ref in backup.items
        }
        names = {ref.uuid: ref.name for ref in backup.items}
        prices = {row.uuid: row for row in self.session.scalars(self._prices())}
        result.compared.extend(
            sorted((str(key), str(item.uuid)) for key, item in items.items() if item)
        )
        available_prices = prices.keys() & {row.uuid for row in backup.prices}
        current = defaultdict(list)
        for row in backup.prices:
            item = items[row.item_uuid]
            existing = prices.get(row.uuid)
            label = names[row.item_uuid]
            if item is None:
                result.add("prices", "protected", label, "Catalog item is missing.")
                continue
            if (
                row.invalidated_at is None
                and row.source in MANUAL_PRICE_SOURCES
                and (self.session.is_admin or row.observed_by_contributor)
            ):
                current[item.id].append(row)
            if existing is not None:
                old = _price(existing, row.item_uuid)
                same = existing.item_id == item.id and old == row
                result.add(
                    "prices",
                    "unchanged" if same else "protected",
                    label,
                    "Existing price observation differs and will be kept.",
                    existing=old,
                )
                if existing.item_id != item.id:
                    available_prices.discard(row.uuid)
                continue
            values = row.model_dump(exclude={"item_uuid"})
            values.update(item_id=item.id, market_context=self.market_context)
            draft = PriceObservation(**values)
            result.add(
                "prices",
                "new",
                label,
                f"Add observation dated {row.observed_at.date()}.",
                record=draft,
                values={},
            )
            available_prices.add(row.uuid)

        self._preview_price_replacements(result, current, prices, names, replace_prices)
        listings = {
            row.uuid: row
            for row in self.session.scalars(
                select(SaleListing).options(joinedload(SaleListing.price_observation))
            )
        }
        linked = {
            row.price_observation.uuid: row.uuid
            for row in listings.values()
            if row.price_observation is not None
        }
        for row in backup.listings:
            item = items[row.item_uuid]
            table = "listings" if row.date_sold is None else "sales"
            label = names[row.item_uuid]
            existing = listings.get(row.uuid)
            if item is None:
                result.add(table, "protected", label, "Catalog item is missing.")
                continue
            if row.price_uuid is not None and (
                row.price_uuid not in available_prices
                or linked.get(row.price_uuid, row.uuid) != row.uuid
            ):
                result.add(table, "protected", label, "Linked price observation is unavailable.")
                continue
            old_link = existing.price_observation if existing else None
            old = (
                _listing(
                    existing,
                    row.item_uuid,
                    old_link.uuid
                    if old_link
                    and old_link.contributor_id == self.session.owner_id
                    and old_link.market_context == self.market_context
                    else None,
                )
                if existing
                else None
            )
            if existing is not None and (
                existing.item_id != item.id
                or (old_link is not None and old.price_uuid is None and row.price_uuid is not None)
            ):
                result.add(
                    table,
                    "protected",
                    label,
                    "Listing identity or price link conflicts.",
                    existing=old,
                )
                continue
            if old == row:
                result.add(table, "unchanged", label, existing=old)
                continue
            values = row.model_dump(exclude={"item_uuid", "price_uuid"})
            values.update(item_id=item.id)
            if old_link is None or old.price_uuid is not None:
                values["price_uuid"] = row.price_uuid
            description = f"{row.lot_quantity} × {label}, {row.asking_price or 'unpriced'} total"
            event = f"sold {row.date_sold.date()}" if row.date_sold else "active"
            detail = f"Add {description}, listed {row.selling_started_at.date()}, {event}."
            if old:
                changed = [
                    key.replace("_", " ")
                    for key in row.model_fields_set
                    if getattr(row, key) != getattr(old, key)
                ]
                detail = (
                    f"Update {description}, {event}. Fields changed: {', '.join(sorted(changed))}."
                )
            result.add(
                table,
                "changed" if old else "new",
                label,
                detail,
                existing=old,
                record=existing or SaleListing(),
                values=values,
            )

        plans = {row.uuid: row for row in self.session.scalars(select(CraftingPlan))}
        for row in backup.plans:
            existing = plans.get(row.uuid)
            old = _plan(existing) if existing else None
            if old == row:
                result.add("plans", "unchanged", row.profession, existing=old)
                continue
            values = row.model_dump(exclude={"plan"})
            values["plan_json"] = json.dumps(row.plan, ensure_ascii=False)
            detail = (
                f"Replace {old.status} plan with {row.status} plan."
                if old
                else f"Add {row.status} plan."
            )
            result.add(
                "plans",
                "changed" if old else "new",
                row.profession,
                detail,
                existing=old,
                record=existing or CraftingPlan(),
                values=values,
            )
        return result

    def _preview_price_replacements(self, result, candidates, own_prices, names, replace_prices):
        if not candidates:
            return
        repository = PriceRepository(self.session)
        latest = {
            row.item_id: row
            for row in repository.latest_valid_for_market(self.market_context, set(candidates))
        }
        newer_manual = self.session.execute(
            select(
                PriceObservation.item_id, PriceObservation.observed_at, PriceObservation.recorded_at
            )
            .where(
                PriceObservation.market_context == self.market_context,
                PriceObservation.item_id.in_(candidates),
                PriceObservation.invalidated_at.is_(None),
                PriceObservation.source.in_(MANUAL_PRICE_SOURCES),
                ~estimated_price_clause(),
            )
            .order_by(PriceObservation.observed_at, PriceObservation.recorded_at)
        )
        newest = {
            item_id: (observed.replace(tzinfo=UTC), recorded.replace(tzinfo=UTC))
            for item_id, observed, recorded in newer_manual
        }
        for item_id, rows in candidates.items():
            row = max(rows, key=lambda price: (price.observed_at, price.recorded_at))
            existing = latest.get(item_id)
            if existing is None or newest.get(item_id, (row.observed_at, row.recorded_at)) <= (
                row.observed_at,
                row.recorded_at,
            ):
                continue
            if unit_price(existing.total_price, existing.lot_quantity) == unit_price(
                row.total_price, row.lot_quantity
            ):
                continue
            restore_uuid = uuid5(NAMESPACE_URL, f"dofus:{self.workspace}:restore-price:{row.uuid}")
            if restore_uuid in own_prices:
                continue
            result.compared.append(
                [str(existing.uuid), *[value.isoformat() for value in newest[item_id]]]
            )
            detail = (
                "Keep the newer manual price. "
                f"Archived price dated {row.observed_at.date()} stays historical."
            )
            if not replace_prices:
                result.add("prices", "protected", names[row.item_uuid], detail)
                continue
            detail = (
                f"Append {unit_price(row.total_price, row.lot_quantity)} kamas each "
                "as a new manual price. "
                f"Current price is {unit_price(existing.total_price, existing.lot_quantity)}."
            )
            draft = PriceObservation(
                uuid=restore_uuid,
                item_id=item_id,
                market_context=self.market_context,
                lot_quantity=row.lot_quantity,
                total_price=row.total_price,
                source="manual",
                observed_by_contributor=True,
                note=f"Price explicitly restored from observation {row.uuid}.",
            )
            result.add("prices", "changed", names[row.item_uuid], detail, record=draft, values={})

    def restore(self, backup: WorkspaceBackup, fingerprint: str, *, replace_prices: bool) -> int:
        lock_sales_write(self.session)
        result = self.preview(backup, replace_prices=replace_prices)
        if fingerprint != result.fingerprint() and result.writes:
            raise ValueError(
                "Data changed after preview. Preview the backup again before applying."
            )
        price_ids = {row.uuid: row.id for row in self.session.scalars(self._prices())}
        restored_at = utc_now()
        for record, _ in result.writes:
            if isinstance(record, PriceObservation):
                if record.observed_at is None:
                    record.observed_at = restored_at
                self.session.add(record)
        self.session.flush()
        for record, _ in result.writes:
            if isinstance(record, PriceObservation):
                price_ids[record.uuid] = record.id
        for record, values in result.writes:
            if isinstance(record, PriceObservation):
                continue
            if "price_uuid" in values:
                values["price_observation_id"] = price_ids.get(values.pop("price_uuid"))
            for key, value in values.items():
                setattr(record, key, value)
            self.session.add(record)
        self.session.commit()
        return len(result.writes)
