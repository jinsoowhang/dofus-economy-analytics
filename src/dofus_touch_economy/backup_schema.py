from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator, model_validator

from dofus_touch_economy.services.crafting_planner import CraftPlan, PlanStatus

MAX_BACKUP_BYTES = 16 * 1024 * 1024
PositiveInteger = Annotated[int, Field(gt=0, le=2**63 - 1)]
PLAN_ADAPTER = TypeAdapter(CraftPlan)


class BackupRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*")
    @classmethod
    def normalize_timestamps(cls, value):
        if isinstance(value, datetime):
            return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
        return value


class BackupItem(BackupRecord):
    uuid: UUID
    name: str
    normalized_name: str
    identity_category: str


class BackupPrice(BackupRecord):
    uuid: UUID
    item_uuid: UUID
    lot_quantity: PositiveInteger
    total_price: PositiveInteger
    source: str
    observed_at: datetime
    recorded_at: datetime
    observed_by_contributor: bool
    note: str | None
    invalidated_at: datetime | None
    invalidation_reason: str | None

    @model_validator(mode="after")
    def validate_invalidation(self):
        if (self.invalidated_at is None) != (self.invalidation_reason is None):
            raise ValueError("A price invalidation requires both its date and reason.")
        return self


class BackupListing(BackupRecord):
    uuid: UUID
    item_uuid: UUID
    price_uuid: UUID | None
    lot_quantity: PositiveInteger
    asking_price: PositiveInteger | None
    selling_started_at: datetime
    date_sold: datetime | None
    recipe_cost_at_sale: Annotated[Decimal, Field(ge=0, max_digits=38, decimal_places=9)] | None
    price_review_snoozed_until: datetime | None
    listing_source: str | None
    sale_source: str | None
    listing_capture_uuid: UUID | None
    sale_capture_uuid: UUID | None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.date_sold is not None and self.date_sold < self.selling_started_at:
            raise ValueError("A sale date cannot precede its listing date.")
        return self


class BackupPlan(BackupRecord):
    uuid: UUID
    status: PlanStatus
    profession: str
    created_at: datetime
    plan: dict

    @field_validator("plan")
    @classmethod
    def validate_plan(cls, value):
        PLAN_ADAPTER.validate_python(value)
        return value


class WorkspaceBackup(BackupRecord):
    version: Literal[1] = 1
    workspace: str
    exported_at: datetime
    items: list[BackupItem]
    prices: list[BackupPrice]
    listings: list[BackupListing]
    plans: list[BackupPlan]

    @model_validator(mode="after")
    def validate_references(self):
        for table in (self.items, self.prices, self.listings, self.plans):
            if len({row.uuid for row in table}) != len(table):
                raise ValueError("The backup contains duplicate row IDs.")
        item_ids = {row.uuid for row in self.items}
        prices = {row.uuid: row for row in self.prices}
        if any(row.item_uuid not in item_ids for row in (*self.prices, *self.listings)):
            raise ValueError("A price or listing refers to a missing catalog item.")
        links = set()
        for row in self.listings:
            if row.price_uuid is None:
                continue
            price = prices.get(row.price_uuid)
            if price is None or price.item_uuid != row.item_uuid or price.uuid in links:
                raise ValueError("A listing has an invalid price reference.")
            links.add(price.uuid)
        return self
