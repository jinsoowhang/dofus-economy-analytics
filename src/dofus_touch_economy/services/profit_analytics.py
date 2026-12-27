from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from statistics import mean
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from dofus_touch_economy.models import Item, ListingEvent, Recipe, SaleListing, utc_now
from dofus_touch_economy.price_confidence import as_utc
from dofus_touch_economy.recipe_scope import recipe_dataset_clause
from dofus_touch_economy.services.listing_evidence import comparable_response, snapshot_response


def _days(start, end):
    return Decimal(str(max((as_utc(end) - as_utc(start)).total_seconds(), 0))) / 86_400


def _decimal(value):
    return str(value) if value is not None else None


def profit_report(session: Session):
    now = utc_now()
    listings = list(session.scalars(select(SaleListing).options(joinedload(SaleListing.item))))
    history = list(
        session.scalars(
            select(ListingEvent)
            .options(joinedload(ListingEvent.cost_snapshot))
            .order_by(ListingEvent.id)
        )
    )
    latest = {event.listing_uuid: event for event in history}
    live_ids = {row.uuid for row in listings}
    item_ids = {row.item_id for row in listings} | {event.item_id for event in latest.values()}
    items = {row.id: row for row in session.scalars(select(Item).where(Item.id.in_(item_ids)))}
    professions = dict(
        session.execute(
            select(Recipe.crafted_item_id, Recipe.profession)
            .where(recipe_dataset_clause(), Recipe.crafted_item_id.in_(item_ids))
            .order_by(Recipe.id)
        ).all()
    )
    entries = defaultdict(list)
    for row in listings:
        event = latest.get(row.uuid)
        snapshot = snapshot_response(event.cost_snapshot) if event else None
        unit_cost = snapshot["unit_cost"] if snapshot else row.recipe_cost_at_sale
        total_cost = Decimal(unit_cost) * row.lot_quantity if unit_cost is not None else None
        days = _days(row.selling_started_at, row.date_sold or now)
        profit = (
            Decimal(row.asking_price) - total_cost
            if row.date_sold is not None and total_cost is not None and row.asking_price is not None
            else None
        )
        entries[row.item_id].append(
            (
                "sold" if row.date_sold else "active",
                days,
                total_cost,
                profit,
                bool(event and event.approximate_since),
            )
        )
    for event in latest.values():
        if event.listing_uuid not in live_ids and event.kind == "withdrawn":
            entries[event.item_id].append(("withdrawn", None, None, None, False))
    grouped = defaultdict(list)
    by_item = []
    for item_id, samples in entries.items():
        item = items[item_id]
        profession = professions.get(item_id)
        grouped[profession].extend(samples)
        by_item.append(
            {
                "item": item.display_name,
                "item_uuid": item.uuid,
                "profession": profession,
                **_summarize(samples),
            }
        )
    return {
        "by_item": sorted(by_item, key=lambda row: (row["item"], str(row["item_uuid"]))),
        "by_profession": [
            {"profession": profession, **_summarize(samples)}
            for profession, samples in sorted(grouped.items(), key=lambda pair: pair[0] or "")
        ],
    }


def _summarize(samples):
    sold = [row for row in samples if row[0] == "sold"]
    profits = [row[3] for row in sold if row[3] is not None]
    capital = [(days, cost) for kind, days, cost, _, _ in samples if cost is not None]
    tied = sum((days * cost for days, cost in capital), Decimal(0))
    total = sum(profits, Decimal(0)) if profits else None
    return {
        "sample_size": len(samples),
        "active_count": sum(row[0] == "active" for row in samples),
        "sold_count": len(sold),
        "withdrawn_count": sum(row[0] == "withdrawn" for row in samples),
        "sell_through": _decimal(Decimal(len(sold)) / len(samples)),
        "days_to_sell": _decimal(mean(row[1] for row in sold) if sold else None),
        "approximate_sale_count": sum(row[4] for row in sold),
        "realized_profit": _decimal(total),
        "profit_sample_size": len(profits),
        "capital_sample_size": len(capital),
        "capital_days": _decimal(tied),
        "profit_per_100_kamas_per_day": _decimal(
            total * 100 / tied if total is not None and tied else None
        ),
    }


def price_tests(session: Session, item_uuid: UUID):
    now = utc_now()
    history = defaultdict(list)
    for event in session.scalars(
        select(ListingEvent)
        .join(Item, Item.id == ListingEvent.item_id)
        .where(Item.uuid == item_uuid)
        .options(joinedload(ListingEvent.comparable_ask), joinedload(ListingEvent.cost_snapshot))
        .order_by(ListingEvent.id)
    ):
        history[event.listing_uuid].append(event)
    lot_sizes = dict(
        session.execute(
            select(SaleListing.uuid, SaleListing.lot_quantity).where(SaleListing.uuid.in_(history))
        ).all()
    )
    groups = defaultdict(list)
    for events in history.values():
        if events[0].kind == "listed" and events[0].asking_price is not None:
            groups[(events[0].asking_price, events[0].roll_label)].append(events)
    return [
        {
            "asking_price": price,
            "roll_label": roll,
            "roll_unknown": roll is None,
            "sample_size": len(series),
            "cutoffs": [_cutoff(series, lot_sizes, now, hours) for hours in (24, 48)],
        }
        for (price, roll), series in sorted(
            groups.items(), key=lambda pair: (pair[0][0], pair[0][1] or "")
        )
    ]


def _cutoff(series, lot_sizes, now, hours):
    outcomes = defaultdict(int)
    profits = []
    asks = []
    lowest_inputs = []
    for events in series:
        first = events[0]
        cutoff = as_utc(first.original_listed_at) + timedelta(hours=hours)
        if cutoff > now:
            outcomes["pending"] += 1
            continue
        included = [event for event in events if as_utc(event.occurred_at) <= cutoff]
        if not included or any(
            event.approximate_since
            and as_utc(event.approximate_since) < cutoff < as_utc(event.occurred_at)
            for event in events
        ):
            outcomes["uncertain"] += 1
            continue
        last = included[-1]
        if last.kind == "listing_reversed":
            outcomes["reversed"] += 1
            continue
        if last.comparable_ask and as_utc(last.comparable_ask.observed_at) <= cutoff:
            asks.append(comparable_response(last.comparable_ask, cutoff))
        snapshot = snapshot_response(last.cost_snapshot)
        if snapshot:
            candidates = [
                part for part in snapshot["ingredients"] if part["confidence"] is not None
            ]
            if candidates:
                weakest = min(candidates, key=lambda part: part["confidence"])
                lowest_inputs.append({"item": weakest["item"], "confidence": weakest["confidence"]})
        if any(event.kind == "repriced" for event in included):
            outcomes["repriced"] += 1
        if last.kind == "sold":
            outcomes["sold"] += 1
            quantity = lot_sizes.get(last.listing_uuid)
            if (
                snapshot
                and snapshot["unit_cost"] is not None
                and last.asking_price is not None
                and quantity
            ):
                profits.append(
                    Decimal(last.asking_price) - Decimal(snapshot["unit_cost"]) * quantity
                )
        elif last.kind == "withdrawn":
            outcomes["withdrawn"] += 1
        else:
            outcomes["still_listed"] += 1

    observed = sum(outcomes[key] for key in ("sold", "withdrawn", "still_listed"))
    sold = outcomes["sold"]
    return {
        "hours": hours,
        "observed_count": observed,
        "sold_count": sold,
        "still_listed_count": outcomes["still_listed"],
        "withdrawn_count": outcomes["withdrawn"],
        "pending_count": outcomes["pending"],
        "uncertain_count": outcomes["uncertain"],
        "reversed_count": outcomes["reversed"],
        "repriced_count": outcomes["repriced"],
        "sell_through": _decimal(Decimal(sold) / observed if observed else None),
        "profit_sample_size": len(profits),
        "profit_per_listing_slot": _decimal(
            sum(profits, Decimal(0)) / observed if observed and len(profits) == sold else None
        ),
        "comparable_asks_at_cutoff": asks,
        "weakest_ingredient": min(lowest_inputs, key=lambda part: part["confidence"], default=None),
    }
