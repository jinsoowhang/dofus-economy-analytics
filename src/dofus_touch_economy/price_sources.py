from sqlalchemy import and_, case, or_

from dofus_touch_economy.models import PriceObservation
from dofus_touch_economy.ownership import OWNER_ID

ESTIMATED_PRICE_SOURCES = ("game_average", "touch_blair_benchmark")
MANUAL_PRICE_SOURCES = ("manual", "manual_estimated_date")
OBSERVED_PRICE_SOURCES = (
    *MANUAL_PRICE_SOURCES,
    "sale_completed",
    "slack_market_capture",
    "slack_sold_capture",
)
TAL_KASHA_OBSERVED_SOURCES = (*OBSERVED_PRICE_SOURCES, "screenshot_pack", "screenshot_average")
TAL_KASHA = "Tal Kasha"


def estimated_price_clause():
    return or_(
        PriceObservation.source.in_(ESTIMATED_PRICE_SOURCES),
        and_(
            PriceObservation.market_context == TAL_KASHA,
            or_(
                and_(
                    PriceObservation.contributor_id != OWNER_ID,
                    PriceObservation.observed_by_contributor.is_(False),
                ),
                PriceObservation.source.not_in(TAL_KASHA_OBSERVED_SOURCES),
            ),
        ),
    )


def is_estimated_price(observation: PriceObservation) -> bool:
    return observation.source in ESTIMATED_PRICE_SOURCES or (
        observation.market_context == TAL_KASHA
        and (
            (observation.contributor_id != OWNER_ID and not observation.observed_by_contributor)
            or observation.source not in TAL_KASHA_OBSERVED_SOURCES
        )
    )


def price_source_rank():
    return case(
        (estimated_price_clause(), 2),
        (PriceObservation.source.in_(OBSERVED_PRICE_SOURCES), 0),
        else_=1,
    )
