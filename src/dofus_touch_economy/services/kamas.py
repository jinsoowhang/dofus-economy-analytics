import json
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from dofus_touch_economy.models import CraftingPlan, KamasEntry, Recipe, RecipeIngredient
from dofus_touch_economy.normalization import normalize_item_name
from dofus_touch_economy.price_confidence import as_utc, ranked_prices
from dofus_touch_economy.repositories.prices import PriceRepository


class KamasTracker:
    def __init__(self, session: Session, market: str):
        self.session = session
        self.market = market

    def batch(self, batch: UUID) -> CraftingPlan | None:
        return self.session.scalar(select(CraftingPlan).where(CraftingPlan.uuid == batch))

    def exists(self, batch: UUID) -> bool:
        return (
            self.session.scalar(select(KamasEntry.id).where(KamasEntry.batch_uuid == batch))
            is not None
        )

    def details(self, plan: CraftingPlan, before: int, after: int) -> dict:
        saved = json.loads(plan.plan_json)
        spent = before - after
        known = saved.get("known_ingredient_cost")
        estimate = (
            Decimal(known) if known is not None and saved.get("missing_prices") == [] else None
        )
        variance = Decimal(spent) - estimate if estimate is not None else None
        return {
            "spent": spent,
            "estimated_spend": str(estimate) if estimate is not None else None,
            "variance": str(variance) if variance is not None else None,
            "stale_ingredient_suspects": self._suspects(plan, saved)
            if variance and variance > 0
            else [],
        }

    def save(self, batch: UUID, before: int, after: int, note: str, details: dict) -> KamasEntry:
        row = KamasEntry(
            batch_uuid=batch,
            before_balance=before,
            after_balance=after,
            note=note,
            details_json=json.dumps(details, sort_keys=True),
        )
        self.session.add(row)
        self.session.flush()
        return row

    def history(self, offset: int, limit: int) -> list[dict]:
        return [
            self.response(row)
            for row in self.session.scalars(
                select(KamasEntry).order_by(KamasEntry.id.desc()).offset(offset).limit(limit)
            )
        ]

    @staticmethod
    def response(row: KamasEntry) -> dict:
        return {
            "uuid": row.uuid,
            "batch": row.batch_uuid,
            "before": row.before_balance,
            "after": row.after_balance,
            "note": row.note,
            "created_at": as_utc(row.created_at),
            **json.loads(row.details_json),
        }

    def _suspects(self, plan: CraftingPlan, saved: dict) -> list[dict]:
        recipe_uuids = {UUID(entry["recipe_uuid"]) for entry in saved.get("steps", [])}
        market_names = saved.get("shopping_list", "").splitlines()[::2]
        shopping = {
            normalize_item_name(name.replace('"', "")) for name in market_names if name.strip()
        }
        recipes = self.session.scalars(
            select(Recipe)
            .where(Recipe.uuid.in_(recipe_uuids))
            .options(selectinload(Recipe.ingredients).selectinload(RecipeIngredient.item))
        )
        ingredients = {
            part.item_id: part.item
            for recipe in recipes
            for part in recipe.ingredients
            if part.item is not None
            and normalize_item_name(part.item.display_name.replace('"', "")) in shopping
        }
        planned = as_utc(plan.created_at)
        suspects = []
        for item_id, group in (
            PriceRepository(self.session)
            .observations_by_item(self.market, set(ingredients))
            .items()
        ):
            known = [
                row
                for row in group
                if as_utc(row.observed_at) <= planned and as_utc(row.recorded_at) <= planned
            ]
            eligible = ranked_prices(known, planned, include_estimates=False)
            if eligible and planned - as_utc(eligible[0].observed_at) > timedelta(days=7):
                quote = eligible[0]
                suspects.append(
                    {
                        "item": ingredients[item_id].display_name,
                        "item_uuid": str(ingredients[item_id].uuid),
                        "observed_at": as_utc(quote.observed_at).isoformat(),
                        "source": quote.source,
                    }
                )
        return sorted(suspects, key=lambda row: (row["item"], row["item_uuid"]))
