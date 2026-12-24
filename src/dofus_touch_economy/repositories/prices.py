from collections import defaultdict
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from dofus_touch_economy.models import PriceObservation, utc_now
from dofus_touch_economy.price_confidence import ranked_prices
from dofus_touch_economy.price_sources import TAL_KASHA, estimated_price_clause, price_source_rank


class PriceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def observations_by_item(
        self,
        market_context: str,
        item_ids: set[int] | None = None,
        *,
        contributor_id: str | None = None,
        include_invalidated: bool = False,
    ) -> dict[int, list[PriceObservation]]:
        if item_ids == set():
            return {}
        query = select(PriceObservation).where(PriceObservation.market_context == market_context)
        if item_ids is not None:
            query = query.where(PriceObservation.item_id.in_(item_ids))
        if contributor_id is not None:
            query = query.where(PriceObservation.contributor_id == contributor_id)
        if not include_invalidated:
            query = query.where(PriceObservation.invalidated_at.is_(None))
        groups = defaultdict(list)
        for row in self._session.scalars(query):
            groups[row.item_id].append(row)
        return dict(groups)

    def latest_valid(
        self, item_id: int, market_context: str, *, include_estimates: bool = False
    ) -> PriceObservation | None:
        if market_context == TAL_KASHA:
            groups = self.observations_by_item(market_context, {item_id})
            rows = ranked_prices(
                groups.get(item_id, []), utc_now(), include_estimates=include_estimates
            )
            return rows[0] if rows else None
        statement = (
            select(PriceObservation)
            .where(
                PriceObservation.item_id == item_id,
                PriceObservation.market_context == market_context,
                PriceObservation.invalidated_at.is_(None),
                *([] if include_estimates else [~estimated_price_clause()]),
            )
            .order_by(
                price_source_rank(),
                PriceObservation.observed_at.desc(),
                PriceObservation.recorded_at.desc(),
                PriceObservation.id.desc(),
            )
            .limit(1)
        )
        return self._session.scalar(statement)

    def latest_valid_for_market(
        self,
        market_context: str,
        item_ids: set[int] | None = None,
        *,
        include_estimates: bool = False,
        contributor_id: str | None = None,
    ) -> list[PriceObservation]:
        if item_ids == set():
            return []
        if market_context == TAL_KASHA:
            groups = self.observations_by_item(
                market_context, item_ids, contributor_id=contributor_id
            )
            now = utc_now()
            return [
                rows[0]
                for group in groups.values()
                if (rows := ranked_prices(group, now, include_estimates=include_estimates))
            ]
        ranked = (
            select(
                PriceObservation.id.label("observation_id"),
                func.row_number()
                .over(
                    partition_by=PriceObservation.item_id,
                    order_by=(
                        price_source_rank(),
                        PriceObservation.observed_at.desc(),
                        PriceObservation.recorded_at.desc(),
                        PriceObservation.id.desc(),
                    ),
                )
                .label("price_rank"),
            )
            .where(
                PriceObservation.market_context == market_context,
                PriceObservation.invalidated_at.is_(None),
                *([] if include_estimates else [~estimated_price_clause()]),
                *([] if item_ids is None else [PriceObservation.item_id.in_(item_ids)]),
                *(
                    []
                    if contributor_id is None
                    else [PriceObservation.contributor_id == contributor_id]
                ),
            )
            .subquery()
        )
        statement = (
            select(PriceObservation)
            .join(ranked, ranked.c.observation_id == PriceObservation.id)
            .where(ranked.c.price_rank == 1)
        )
        return list(self._session.scalars(statement))

    def latest_two_valid_for_items(
        self,
        item_ids: set[int],
        market_context: str,
    ) -> list[PriceObservation]:
        if not item_ids:
            return []
        if market_context == TAL_KASHA:
            groups = self.observations_by_item(market_context, item_ids)
            now = utc_now()
            return [
                row
                for group in groups.values()
                for row in ranked_prices(group, now, include_estimates=False)[:2]
            ]
        ranked = (
            select(
                PriceObservation.id.label("observation_id"),
                PriceObservation.item_id.label("item_id"),
                func.row_number()
                .over(
                    partition_by=PriceObservation.item_id,
                    order_by=(
                        price_source_rank(),
                        PriceObservation.observed_at.desc(),
                        PriceObservation.recorded_at.desc(),
                        PriceObservation.id.desc(),
                    ),
                )
                .label("price_rank"),
            )
            .where(
                PriceObservation.item_id.in_(item_ids),
                PriceObservation.market_context == market_context,
                PriceObservation.invalidated_at.is_(None),
                ~estimated_price_clause(),
            )
            .subquery()
        )
        statement = (
            select(PriceObservation)
            .join(ranked, ranked.c.observation_id == PriceObservation.id)
            .where(ranked.c.price_rank <= 2)
            .order_by(ranked.c.item_id, ranked.c.price_rank)
        )
        return list(self._session.scalars(statement))

    def history(self, item_id: int, market_context: str, limit: int = 20) -> list[PriceObservation]:
        statement = (
            select(PriceObservation)
            .where(
                PriceObservation.item_id == item_id,
                PriceObservation.market_context == market_context,
            )
            .order_by(
                PriceObservation.observed_at.desc(),
                PriceObservation.recorded_at.desc(),
                PriceObservation.id.desc(),
            )
            .limit(limit)
        )
        return list(self._session.scalars(statement))

    def get_by_uuid(self, observation_uuid: UUID, market_context: str) -> PriceObservation | None:
        return self._session.scalar(
            select(PriceObservation).where(
                PriceObservation.uuid == observation_uuid,
                PriceObservation.market_context == market_context,
            )
        )

    def invalidate_daily_price_group(
        self,
        observation: PriceObservation,
        *,
        day_start: datetime,
        day_end: datetime,
        invalidated_at: datetime,
        reason: str,
    ) -> int:
        result = self._session.execute(
            update(PriceObservation)
            .where(
                PriceObservation.item_id == observation.item_id,
                PriceObservation.market_context == observation.market_context,
                PriceObservation.total_price == observation.total_price,
                PriceObservation.observed_at >= day_start,
                PriceObservation.observed_at < day_end,
                PriceObservation.invalidated_at.is_(None),
            )
            .values(invalidated_at=invalidated_at, invalidation_reason=reason)
            .execution_options(synchronize_session="fetch")
        )
        return result.rowcount
