import json
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from dofus_touch_economy.models import CraftingPlan, Item, PriceObservation, Recipe, SaleListing
from dofus_touch_economy.price_confidence import (
    Confidence,
    as_utc,
    confidence_of,
    has_conflict,
    observed_unit_price,
    preceding_price,
    ranked_prices,
)
from dofus_touch_economy.recipe_scope import recipe_dataset_clause
from dofus_touch_economy.repositories.prices import PriceRepository


@dataclass(frozen=True)
class CraftCost:
    recipe_cost: Decimal | None
    confidence: int | None
    weakest_ingredient: str | None
    missing_ingredients: list[str]


def recipe_costs(
    session: Session,
    market: str,
    recipes: list[Recipe],
    now: datetime,
    *,
    groups: dict[int, list[PriceObservation]] | None = None,
) -> dict[int, CraftCost]:
    if groups is None:
        ingredient_ids = {
            ingredient.item_id
            for recipe in recipes
            for ingredient in recipe.ingredients
            if ingredient.item_id is not None
        }
        groups = PriceRepository(session).observations_by_item(market, ingredient_ids)
    prices = {}
    for item_id, group in groups.items():
        rows = ranked_prices(group, now, include_estimates=False)
        if rows:
            prices[item_id] = (observed_unit_price(rows[0]), confidence_of(rows[0], group, now))
    result = {}
    for recipe in recipes:
        missing = []
        components = []
        for ingredient in recipe.ingredients:
            price = prices.get(ingredient.item_id)
            if price is None:
                missing.append(ingredient.raw_name)
            else:
                amount, score = price
                components.append(
                    (score.confidence, ingredient.raw_name, amount * ingredient.quantity)
                )
        if missing or not components:
            result[recipe.crafted_item_id] = CraftCost(
                None, None, missing[0] if missing else None, missing
            )
        else:
            weakest = min(components)
            result[recipe.crafted_item_id] = CraftCost(
                sum((part[2] for part in components), Decimal(0)),
                weakest[0],
                weakest[1],
                [],
            )
    return result


def latest_conflict(group: list[PriceObservation]) -> PriceObservation | None:
    newest = max(group, key=lambda row: (as_utc(row.recorded_at), row.id))
    previous = preceding_price(newest, group)
    return newest if has_conflict(newest, previous) else None


@dataclass(frozen=True)
class RepriceEntry:
    item: str
    item_uuid: UUID
    price: Decimal
    confidence: Confidence
    value_at_stake: Decimal
    priority: Decimal
    active_listing_units: int
    saved_plan_units: int
    reasons: list[str]


def _ingredient_demand(session: Session) -> tuple[Counter[int], Counter[int]]:
    listings = dict(
        session.execute(
            select(SaleListing.item_id, func.sum(SaleListing.lot_quantity))
            .where(SaleListing.date_sold.is_(None))
            .group_by(SaleListing.item_id)
        ).all()
    )
    plan_steps = Counter()
    for snapshot in session.scalars(
        select(CraftingPlan.plan_json).where(CraftingPlan.status != "listed")
    ):
        for step in json.loads(snapshot)["steps"]:
            plan_steps[UUID(step["item_uuid"])] += step["quantity"]
    recipes = session.execute(
        select(Recipe, Item.uuid)
        .join(Item, Recipe.crafted_item_id == Item.id)
        .where(
            recipe_dataset_clause(),
            (Recipe.crafted_item_id.in_(listings) | Item.uuid.in_(plan_steps)),
        )
        .options(selectinload(Recipe.ingredients))
        .order_by(Recipe.id.desc())
    )
    active_demand = Counter()
    plan_demand = Counter()
    seen = set()
    for recipe, item_uuid in recipes:
        if recipe.crafted_item_id in seen:
            continue
        seen.add(recipe.crafted_item_id)
        for ingredient in recipe.ingredients:
            if ingredient.item_id is not None:
                active_demand[ingredient.item_id] += ingredient.quantity * listings.get(
                    recipe.crafted_item_id, 0
                )
                plan_demand[ingredient.item_id] += ingredient.quantity * plan_steps[item_uuid]
    return active_demand, plan_demand


def reprice_queue(session: Session, market: str, now: datetime) -> list[RepriceEntry]:
    active, plans = _ingredient_demand(session)
    groups = PriceRepository(session).observations_by_item(market)
    items = {row.id: row for row in session.scalars(select(Item).where(Item.id.in_(groups)))}
    queue = []
    for item_id, group in groups.items():
        row = ranked_prices(group, now, include_estimates=True)[0]
        score = confidence_of(row, group, now)
        conflict = latest_conflict(group)
        reasons = []
        if score.stale:
            reasons.append("Stale price")
        if score.confidence < 90:
            reasons.append(f"{score.confidence_label} confidence from {row.source}")
        if conflict is not None:
            reasons.append(f"Conflicting {conflict.source} observation")
        if not reasons:
            continue
        if active[item_id]:
            reasons.append(f"{active[item_id]} ingredient units in active listings")
        if plans[item_id]:
            reasons.append(f"{plans[item_id]} ingredient units in saved plans")
        unit_price = observed_unit_price(row)
        value = unit_price * max(1, active[item_id] + plans[item_id])
        queue.append(
            RepriceEntry(
                items[item_id].display_name,
                items[item_id].uuid,
                unit_price,
                score,
                value,
                value * (100 - score.confidence),
                active[item_id],
                plans[item_id],
                reasons,
            )
        )
    return sorted(
        queue, key=lambda entry: (-entry.priority, entry.item.casefold(), str(entry.item_uuid))
    )
