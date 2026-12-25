"""Private Tal Kasha listing evidence and the frozen cost of one crafted unit."""

import json
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from dofus_touch_economy.models import (
    ComparableAsk,
    Item,
    ListingCostSnapshot,
    ListingEvent,
    Recipe,
    RecipeIngredient,
    SaleListing,
)
from dofus_touch_economy.price_confidence import (
    as_utc,
    confidence_of,
    observed_unit_price,
    ranked_prices,
)
from dofus_touch_economy.price_sources import TAL_KASHA
from dofus_touch_economy.recipe_scope import recipe_dataset_clause
from dofus_touch_economy.repositories.prices import PriceRepository
from dofus_touch_economy.schemas import ListingEvidenceInput


class ListingEvidence:
    def __init__(self, session: Session) -> None:
        self.session = session

    def cost_inputs(self, item_ids: set[int], now: datetime):
        recipes = {
            recipe.crafted_item_id: recipe
            for recipe in self.session.scalars(
                select(Recipe)
                .where(Recipe.crafted_item_id.in_(item_ids), recipe_dataset_clause())
                .options(selectinload(Recipe.ingredients).selectinload(RecipeIngredient.item))
                .order_by(Recipe.id)
            )
        }
        ingredient_ids = {
            part.item_id
            for recipe in recipes.values()
            for part in recipe.ingredients
            if part.item_id is not None
        }
        prices = {}
        for item_id, group in (
            PriceRepository(self.session).observations_by_item(TAL_KASHA, ingredient_ids).items()
        ):
            ranked = ranked_prices(group, now, include_estimates=False)
            if ranked:
                prices[item_id] = (ranked[0], confidence_of(ranked[0], group, now).confidence)
        return recipes, prices

    @staticmethod
    def breakdown(recipe, prices, actual: dict[UUID, int]) -> dict:
        ingredients = recipe.ingredients if recipe is not None else []
        if set(actual) - {part.item.uuid for part in ingredients if part.item is not None}:
            raise ValueError("Actual unit prices must refer to ingredients of the verified recipe.")
        lines = []
        total = Decimal(0)
        for part in ingredients:
            item_uuid = part.item.uuid if part.item is not None else None
            observed, confidence = prices.get(part.item_id, (None, None))
            if item_uuid in actual:
                unit = Decimal(actual[item_uuid])
                source, confidence, observation_uuid = "actual", None, None
            elif observed is not None:
                unit = observed_unit_price(observed)
                source, observation_uuid = observed.source, str(observed.uuid)
            else:
                unit = source = observation_uuid = None
            if unit is not None:
                total += unit * part.quantity
            lines.append(
                {
                    "item": part.raw_name,
                    "item_uuid": str(item_uuid) if item_uuid else None,
                    "quantity": part.quantity,
                    "unit_price": str(unit) if unit is not None else None,
                    "source": source,
                    "confidence": confidence,
                    "observation_uuid": observation_uuid,
                    "lot_quantity": observed.lot_quantity if observation_uuid else None,
                    "observed_at": as_utc(observed.observed_at).isoformat()
                    if observation_uuid
                    else None,
                }
            )
        if not lines or any(line["unit_price"] is None for line in lines):
            status = "incomplete"
        elif all(line["source"] == "actual" for line in lines):
            status = "actual"
        else:
            status = "quoted"
        return {
            "recipe_uuid": str(recipe.uuid) if recipe is not None else None,
            "status": status,
            "unit_cost": str(total) if status != "incomplete" else None,
            "ingredients": lines,
        }

    def snapshot(self, item_id: int, detail: dict, now: datetime) -> ListingCostSnapshot:
        row = ListingCostSnapshot(item_id=item_id, captured_at=now, details_json=json.dumps(detail))
        self.session.add(row)
        return row

    def comparable(
        self, item_id: int, command: ListingEvidenceInput, now: datetime, roll: str | None
    ) -> ComparableAsk | None:
        if command.lowest_ask is None:
            return None
        row = ComparableAsk(
            item_id=item_id,
            asking_price=command.lowest_ask,
            roll_label=roll,
            source=command.ask_source,
            observed_at=command.ask_observed_at or now,
            recorded_at=now,
        )
        self.session.add(row)
        return row

    def latest(self, listing_uuids: list[UUID]) -> dict[UUID, ListingEvent]:
        latest_ids = (
            select(func.max(ListingEvent.id))
            .where(ListingEvent.listing_uuid.in_(listing_uuids))
            .group_by(ListingEvent.listing_uuid)
        )
        return {
            row.listing_uuid: row
            for row in self.session.scalars(
                select(ListingEvent)
                .where(ListingEvent.id.in_(latest_ids))
                .options(
                    joinedload(ListingEvent.cost_snapshot), joinedload(ListingEvent.comparable_ask)
                )
            )
        }

    def latest_comparables(self, latest: dict[UUID, ListingEvent]) -> dict[UUID, ComparableAsk]:
        if not latest:
            return {}
        candidates = self.session.execute(
            select(ListingEvent.listing_uuid, ComparableAsk)
            .join(ComparableAsk, ComparableAsk.id == ListingEvent.comparable_ask_id)
            .where(ListingEvent.listing_uuid.in_(latest))
            .distinct()
            .order_by(ComparableAsk.observed_at.desc(), ComparableAsk.id.desc())
        )
        result = {}
        for listing_uuid, ask in candidates:
            if ask.roll_label == latest[listing_uuid].roll_label:
                result.setdefault(listing_uuid, ask)
        return result

    def append(
        self,
        listing: SaleListing,
        kind: str,
        when: datetime,
        *,
        prior: ListingEvent | None = None,
        previous_price: int | None = None,
        comparable: ComparableAsk | None = None,
        snapshot: ListingCostSnapshot | None = None,
        roll: str | None = None,
        approximate_since: datetime | None = None,
    ) -> None:
        self.session.add(
            ListingEvent(
                listing_uuid=listing.uuid,
                item_id=listing.item_id,
                kind=kind,
                original_listed_at=listing.selling_started_at,
                occurred_at=when,
                approximate_since=approximate_since,
                previous_price=previous_price,
                asking_price=listing.asking_price,
                roll_label=roll if roll is not None else (prior.roll_label if prior else None),
                comparable_ask=(
                    comparable
                    if comparable is not None
                    else prior.comparable_ask
                    if prior and (roll is None or prior.roll_label == roll)
                    else None
                ),
                cost_snapshot=snapshot
                if snapshot is not None
                else (prior.cost_snapshot if prior else None),
            )
        )

    def events(self, listing_uuid: UUID | None, offset: int, limit: int):
        query = select(ListingEvent, Item.uuid).join(Item, Item.id == ListingEvent.item_id)
        if listing_uuid is not None:
            query = query.where(ListingEvent.listing_uuid == listing_uuid)
        return self.session.execute(
            query.options(
                joinedload(ListingEvent.cost_snapshot), joinedload(ListingEvent.comparable_ask)
            )
            .order_by(ListingEvent.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()


def snapshot_response(snapshot: ListingCostSnapshot | None) -> dict | None:
    if snapshot is None:
        return None
    return {
        **json.loads(snapshot.details_json),
        "uuid": snapshot.uuid,
        "captured_at": as_utc(snapshot.captured_at).isoformat(),
    }


def comparable_response(ask: ComparableAsk | None, now: datetime) -> dict | None:
    if ask is None:
        return None
    return {
        "uuid": ask.uuid,
        "price": ask.asking_price,
        "roll_label": ask.roll_label,
        "roll_unknown": ask.roll_label is None,
        "source": ask.source,
        "observed_at": as_utc(ask.observed_at).isoformat(),
        "age_days": (as_utc(now) - as_utc(ask.observed_at)).days,
    }
