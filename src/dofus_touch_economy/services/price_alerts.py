from dataclasses import asdict
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from dofus_touch_economy.models import ComparableAsk, Item, Recipe, RecipeIngredient, utc_now
from dofus_touch_economy.price_confidence import as_utc, confidence_of, ranked_prices
from dofus_touch_economy.recipe_scope import recipe_dataset_clause
from dofus_touch_economy.repositories.prices import PriceRepository
from dofus_touch_economy.services.craftable_confidence import confidence_for_items
from dofus_touch_economy.services.listing_evidence import comparable_response


def stale_prices(session: Session, market: str, ingredient_days: int, equipment_hours: int):
    now = utc_now()
    ingredient_ids = set(
        session.scalars(
            select(RecipeIngredient.item_id)
            .join(Recipe)
            .where(recipe_dataset_clause(), RecipeIngredient.item_id.is_not(None))
            .distinct()
        )
    )
    rows = []
    for group in PriceRepository(session).observations_by_item(market, ingredient_ids).values():
        ranked = ranked_prices(group, now, include_estimates=False)
        if not ranked:
            continue
        quote = ranked[0]
        quality = confidence_of(quote, group, now)
        observed = as_utc(quote.observed_at)
        stale = now - observed > timedelta(days=ingredient_days)
        low = quality.confidence < 80
        if stale or low:
            rows.append(
                {
                    "kind": "ingredient",
                    "item": quote.item.display_name,
                    "item_uuid": quote.item.uuid,
                    "observed_at": observed,
                    "source": quote.source,
                    "stale": stale,
                    "confidence": quality.confidence,
                    "low_confidence": low,
                    "weakest_inputs": [],
                }
            )

    latest = {}
    for ask, item in session.execute(
        select(ComparableAsk, Item)
        .join(Item, Item.id == ComparableAsk.item_id)
        .where(ComparableAsk.observed_at <= now)
        .order_by(ComparableAsk.observed_at.desc(), ComparableAsk.id.desc())
    ):
        latest.setdefault((ask.item_id, ask.roll_label), (ask, item))
    scores = confidence_for_items(session, market, list({item.uuid for _, item in latest.values()}))
    for ask, item in latest.values():
        observed = as_utc(ask.observed_at)
        stale = now - observed > timedelta(hours=equipment_hours)
        score = scores.get(item.uuid)
        confidence = score.overall_confidence if score else None
        low = confidence is not None and confidence < 80
        if stale or low:
            rows.append(
                {
                    "kind": "equipment",
                    "item": item.display_name,
                    "item_uuid": item.uuid,
                    "observed_at": observed,
                    "source": ask.source,
                    "comparable_ask": comparable_response(ask, now),
                    "stale": stale,
                    "confidence": confidence,
                    "low_confidence": low,
                    "weakest_inputs": [asdict(part) for part in score.weakest_inputs]
                    if score
                    else [],
                }
            )
    return sorted(rows, key=lambda row: (not row["stale"], row["observed_at"], row["item"]))
