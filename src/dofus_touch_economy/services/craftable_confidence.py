"""Current price confidence for verified Tal Kasha craftables."""

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from dofus_touch_economy.models import Item, PriceObservation, Recipe, RecipeIngredient, utc_now
from dofus_touch_economy.ownership import OWNER_ID
from dofus_touch_economy.price_confidence import (
    Confidence,
    as_utc,
    confidence_of,
    observed_unit_price,
    ranked_prices,
)
from dofus_touch_economy.price_sources import TAL_KASHA
from dofus_touch_economy.recipe_scope import recipe_dataset_clause
from dofus_touch_economy.repositories.prices import PriceRepository

_FRESH_MANUAL_SCORE = 95
_MISSING_CAP = 40


@dataclass(frozen=True)
class ConfidenceInput:
    kind: Literal["equipment", "ingredient"]
    item: str
    confidence: int | None
    source: str | None
    age_days: int | None
    stale: bool | None


@dataclass(frozen=True)
class RecheckGain:
    kind: Literal["equipment", "ingredient"]
    item: str
    points: int


@dataclass(frozen=True)
class CraftableConfidence:
    overall_confidence: int
    band: str
    tier: str
    equipment_confidence: int | None
    ingredient_confidence: int | None
    weakest_inputs: tuple[ConfidenceInput, ...]
    missing_inputs: tuple[ConfidenceInput, ...]
    stale_inputs: tuple[ConfidenceInput, ...]
    top_recheck_gain: RecheckGain | None


def _rounded(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_HALF_UP))


def _score(equipment: int, ingredients: Decimal, *, incomplete: bool) -> int:
    overall = _rounded((Decimal(equipment) + ingredients) / 2)
    return min(overall, _MISSING_CAP) if incomplete else overall


def _price_evidence(group: list[PriceObservation], now: datetime) -> PriceObservation | None:
    ranked = ranked_prices(group, now, include_estimates=False)
    if ranked:
        return ranked[0]
    # An eligible online reference can inform research confidence, without entering costing.
    return max(
        (
            row
            for row in group
            if row.source == "online"
            and (row.contributor_id == OWNER_ID or row.observed_by_contributor)
        ),
        key=lambda row: (as_utc(row.observed_at), as_utc(row.recorded_at), row.id),
        default=None,
    )


def _input(
    kind: Literal["equipment", "ingredient"],
    item: str,
    quote: tuple[PriceObservation, Confidence] | None,
) -> ConfidenceInput:
    if quote is None:
        return ConfidenceInput(kind, item, None, None, None, None)
    observation, quality = quote
    return ConfidenceInput(
        kind, item, quality.confidence, observation.source, quality.age_days, quality.stale
    )


def _craftable_score(
    recipe: Recipe, quotes: dict[int, tuple[PriceObservation, Confidence]]
) -> CraftableConfidence:
    equipment = _input(
        "equipment", recipe.crafted_item.display_name, quotes.get(recipe.crafted_item_id)
    )
    # Rechecking one quote affects every recipe slot that uses that ingredient.
    quantities: dict[int | str, tuple[RecipeIngredient, int]] = {}
    for part in recipe.ingredients:
        key = part.item_id if part.item_id is not None else part.normalized_name
        original, quantity = quantities.get(key, (part, 0))
        quantities[key] = (original, quantity + part.quantity)

    ingredients = []
    known: list[tuple[ConfidenceInput, Decimal, int]] = []
    for part, quantity in quantities.values():
        quote = quotes.get(part.item_id) if part.item_id is not None else None
        evidence = _input("ingredient", part.raw_name, quote)
        ingredients.append(evidence)
        if quote is not None:
            observation, quality = quote
            known.append(
                (evidence, observed_unit_price(observation) * quantity, quality.confidence)
            )
    if not ingredients:
        ingredients.append(_input("ingredient", "Recipe ingredients", None))

    components = [equipment, *ingredients]
    missing = tuple(part for part in components if part.confidence is None)
    stale = tuple(part for part in components if part.stale)
    total = sum((amount for _, amount, _ in known), Decimal(0))
    weighted = (
        sum((score * amount for _, amount, score in known), Decimal(0)) / total
        if total
        else Decimal(0)
    )
    equipment_score = equipment.confidence or 0
    incomplete = bool(missing)
    overall = _score(equipment_score, weighted, incomplete=incomplete)
    weakest_score = min(
        (part.confidence for part in components if part.confidence is not None), default=None
    )
    weakest = missing or tuple(part for part in components if part.confidence == weakest_score)

    equipment_gain = (
        _score(
            max(equipment_score, _FRESH_MANUAL_SCORE),
            weighted,
            incomplete=any(part.kind == "ingredient" for part in missing),
        )
        - overall
    )
    gains = [RecheckGain("equipment", equipment.item, equipment_gain)]
    for part, amount, score in known:
        delta = max(0, _FRESH_MANUAL_SCORE - score) * amount / total
        refreshed = _score(equipment_score, weighted + delta, incomplete=incomplete)
        gains.append(RecheckGain("ingredient", part.item, refreshed - overall))
    best = max(gains, key=lambda gain: gain.points)

    if overall >= 90:
        tier, band = "gold", "craft-ready"
    elif overall >= 80:
        tier, band = "silver", "craft-ready"
    elif overall >= 60:
        tier, band = "bronze", "verify"
    else:
        tier, band = "grey", "research"
    return CraftableConfidence(
        overall,
        band,
        tier,
        equipment.confidence,
        _rounded(weighted) if total else None,
        weakest,
        missing,
        stale,
        best if best.points > 0 else None,
    )


def recipe_confidence_inputs(
    session: Session, recipes: list[Recipe]
) -> dict[int, list[PriceObservation]]:
    item_ids = {recipe.crafted_item_id for recipe in recipes}
    item_ids.update(
        part.item_id
        for recipe in recipes
        for part in recipe.ingredients
        if part.item_id is not None
    )
    return PriceRepository(session).observations_by_item(TAL_KASHA, item_ids)


def craftable_confidences(
    recipes: list[Recipe], groups: dict[int, list[PriceObservation]], now: datetime
) -> dict[UUID, CraftableConfidence]:
    quotes = {}
    for item_id, group in groups.items():
        observation = _price_evidence(group, now)
        if observation is not None:
            quotes[item_id] = (observation, confidence_of(observation, group, now))
    return {recipe.crafted_item.uuid: _craftable_score(recipe, quotes) for recipe in recipes}


def confidence_for_items(
    session: Session, market: str, item_uuids: list[UUID]
) -> dict[UUID, CraftableConfidence]:
    if market != TAL_KASHA or not item_uuids:
        return {}
    latest_ids = (
        select(func.max(Recipe.id))
        .join(Item, Recipe.crafted_item_id == Item.id)
        .where(Item.uuid.in_(item_uuids), recipe_dataset_clause())
        .group_by(Recipe.crafted_item_id)
    )
    recipes = list(
        session.scalars(
            select(Recipe)
            .where(Recipe.id.in_(latest_ids))
            .options(joinedload(Recipe.crafted_item), selectinload(Recipe.ingredients))
        )
    )
    return craftable_confidences(recipes, recipe_confidence_inputs(session, recipes), utc_now())
