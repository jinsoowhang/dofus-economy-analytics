from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from dofus_touch_economy.models import PriceObservation
from dofus_touch_economy.ownership import OWNER_ID
from dofus_touch_economy.price_sources import is_estimated_price

PriceSource = Literal["manual", "sale_completed", "screenshot_pack", "screenshot_average", "online"]
STALE_DAYS = 14
_SOURCE_ALIASES = {
    "manual_estimated_date": "manual",
    "slack_market_capture": "screenshot_pack",
    "slack_sold_capture": "sale_completed",
}
_BASE_SCORES = {
    "manual": 95,
    "sale_completed": 90,
    "screenshot_pack": 80,
    "screenshot_average": 60,
    "online": 30,
}


def as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def observed_unit_price(row: PriceObservation) -> Decimal:
    return Decimal(row.total_price) / row.lot_quantity


def age_days(row: PriceObservation, now: datetime) -> int:
    return max((as_utc(now) - as_utc(row.observed_at)).days, 0)


def _source(row: PriceObservation) -> str:
    if row.contributor_id != OWNER_ID and not row.observed_by_contributor:
        return "unverified"
    return _SOURCE_ALIASES.get(row.source, row.source)


def _label(score: int) -> str:
    if score >= 90:
        return "High"
    if score >= 75:
        return "High-Medium"
    return "Medium" if score >= 50 else "Low"


@dataclass(frozen=True)
class Confidence:
    confidence: int
    confidence_label: str
    age_days: int
    stale: bool
    corroborated: bool


def confidence_of(
    row: PriceObservation, candidates: list[PriceObservation], now: datetime
) -> Confidence:
    age = age_days(row, now)
    stale = age >= STALE_DAYS
    source = _source(row)
    score = max(_BASE_SCORES.get(source, 10) - 2 * max(age - 3, 0), 10)
    amount = observed_unit_price(row)
    corroborated = (
        not stale
        and source in _BASE_SCORES
        and any(
            (candidate.invalidated_at is None or as_utc(candidate.invalidated_at) > as_utc(now))
            and (other := _source(candidate)) != source
            and other in _BASE_SCORES
            and age_days(candidate, now) < STALE_DAYS
            and max(amount, match := observed_unit_price(candidate))
            <= min(amount, match) * Decimal("1.10")
            for candidate in candidates
        )
    )
    score = min(score + 10 * corroborated, 100)
    return Confidence(score, _label(score), age, stale, corroborated)


def _recency(row: PriceObservation):
    return as_utc(row.observed_at), as_utc(row.recorded_at), row.id or 0


def _recorded_order(row: PriceObservation):
    return as_utc(row.recorded_at), row.id or 0


def ranked_prices(
    rows: list[PriceObservation], now: datetime, *, include_estimates: bool
) -> list[PriceObservation]:
    eligible = [row for row in rows if not is_estimated_price(row)]
    if not eligible and include_estimates:
        eligible = rows
    fresh = [row for row in rows if age_days(row, now) < STALE_DAYS]
    override = max(
        (
            row
            for row in eligible
            if row.override_audit_id is not None and age_days(row, now) < STALE_DAYS
        ),
        key=_recorded_order,
        default=None,
    )
    if override is not None:
        override = max(
            [
                override,
                *(
                    row
                    for row in fresh
                    if _source(row) == "manual"
                    and row.contributor_id == OWNER_ID
                    and as_utc(row.observed_at) >= as_utc(override.observed_at)
                ),
            ],
            key=_recorded_order,
        )
    return sorted(
        eligible,
        key=lambda row: (
            row is override,
            age_days(row, now) < STALE_DAYS,
            confidence_of(row, fresh, now).confidence if age_days(row, now) < STALE_DAYS else 0,
            _recency(row),
        ),
        reverse=True,
    )


def has_conflict(row: PriceObservation, previous: PriceObservation | None) -> bool:
    if previous is None:
        return False
    before = observed_unit_price(previous)
    return abs(observed_unit_price(row) - before) > before * Decimal("0.30")


def preceding_price(row: PriceObservation, candidates: list[PriceObservation]):
    event_time = as_utc(row.recorded_at)
    previous = [
        candidate
        for candidate in candidates
        if candidate.id != row.id
        and _recorded_order(candidate) < _recorded_order(row)
        and (candidate.invalidated_at is None or as_utc(candidate.invalidated_at) > event_time)
    ]
    return next(iter(ranked_prices(previous, event_time, include_estimates=True)), None)
