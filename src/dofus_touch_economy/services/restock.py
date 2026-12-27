from collections import Counter
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from dofus_touch_economy.models import ComparableAsk, Item, utc_now
from dofus_touch_economy.price_confidence import as_utc
from dofus_touch_economy.repositories.sales import SalesRepository
from dofus_touch_economy.services.crafting_planner import market_list
from dofus_touch_economy.services.listing_evidence import ListingEvidence, comparable_response
from dofus_touch_economy.services.sales import OutOfStockItem


def restock_details(session: Session, page: list[OutOfStockItem]):
    now = utc_now()
    item_ids = dict(
        session.execute(
            select(Item.uuid, Item.id).where(Item.uuid.in_([row.item_uuid for row in page]))
        ).all()
    )
    latest_sales = {}
    for sale in SalesRepository(session).sold():
        latest_sales.setdefault(sale.item_id, sale.uuid)
    evidence = ListingEvidence(session)
    events = evidence.latest(
        [latest_sales[item_id] for item_id in item_ids.values() if item_id in latest_sales]
    )
    asks = {}
    for ask in session.scalars(
        select(ComparableAsk)
        .where(ComparableAsk.item_id.in_(item_ids.values()), ComparableAsk.observed_at <= now)
        .order_by(ComparableAsk.observed_at.desc(), ComparableAsk.id.desc())
    ):
        asks.setdefault((ask.item_id, ask.roll_label), ask)
    recipes, prices = evidence.cost_inputs(set(item_ids.values()), now)
    buy = Counter()
    details = []
    for row in page:
        item_id = item_ids[row.item_uuid]
        event = events.get(latest_sales.get(item_id))
        ask = asks.get((item_id, event.roll_label if event else None))
        cost = evidence.breakdown(recipes.get(item_id), prices, {})
        unit_cost = Decimal(cost["unit_cost"]) if cost["unit_cost"] is not None else None
        net = roi = stress = score = None
        quantity = 0
        passes = False
        if ask is not None and unit_cost is not None and unit_cost > 0:
            price = Decimal(ask.asking_price)
            net = price * Decimal("0.98") - unit_cost
            roi = net / unit_cost
            stress = price * Decimal("0.862") - unit_cost * Decimal("1.05")
            score = roi / 7
            passes = stress >= 10_000 and (
                (net >= 20_000 and roi >= Decimal("0.40")) or (net >= 10_000 and roi >= 1)
            )
            cap = 2 if price > 200_000 else 3 if price >= 100_000 else 4 if price >= 50_000 else 5
            quantity = min(row.suggested_restock_quantity + 1, cap)
            if passes:
                for part in cost["ingredients"]:
                    buy[part["item"]] += part["quantity"] * quantity
        details.append(
            {
                "comparable_ask": comparable_response(ask, now),
                "ask_age_hours": (now - as_utc(ask.observed_at)).total_seconds() / 3600
                if ask
                else None,
                "current_recipe_cost": str(unit_cost) if unit_cost is not None else None,
                "net_profit_each": str(net) if net is not None else None,
                "net_roi": str(roi) if roi is not None else None,
                "stress_profit_each": str(stress) if stress is not None else None,
                "roi_per_day": str(score) if score is not None else None,
                "suggested_restock_quantity": quantity,
                "passes_profit_gates": passes,
            }
        )
    return details, market_list([(name, qty, False) for name, qty in buy.items()])
