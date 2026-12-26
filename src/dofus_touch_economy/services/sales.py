from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta, tzinfo
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from dofus_touch_economy.catalog_scope import active_catalog_item_clause
from dofus_touch_economy.models import Item, PriceObservation, Recipe, SaleListing, SourceRecord
from dofus_touch_economy.normalization import normalize_item_name
from dofus_touch_economy.price_confidence import ranked_prices
from dofus_touch_economy.price_sources import (
    OBSERVED_PRICE_SOURCES,
    TAL_KASHA,
    estimated_price_clause,
    price_source_rank,
)
from dofus_touch_economy.recipe_scope import DOFUS_3_RECIPE_DATASET, recipe_dataset_clause
from dofus_touch_economy.repositories.catalog import CatalogRepository
from dofus_touch_economy.repositories.sales import SalesRepository
from dofus_touch_economy.schemas import (
    CurrentPriceResponse,
    SaleItemChoiceResponse,
    SaleListingCreate,
    SaleListingResponse,
    SalePriceUpdate,
)
from dofus_touch_economy.services.listing_evidence import ListingEvidence, snapshot_response
from dofus_touch_economy.services.pricing import (
    IngredientPrice,
    PriceService,
    calculate_recipe_metrics,
    price_freshness,
    unit_price,
)

SaleSortField = Literal[
    "name",
    "category",
    "price",
    "cost",
    "profit",
    "started",
    "relisted",
    "sold",
]
SaleSortDirection = Literal["asc", "desc"]
ACTIVE_PRICE_REVIEW_DAYS = 14
PRICE_REVIEW_SNOOZE_DAYS = 7
ACTIVE_PRICE_MARKDOWN_PERCENT = 5
PriceReviewSortField = Literal[
    "name", "age", "price", "cost", "profit", "suggested", "started", "relisted"
]


SELLING_CAP = 182
SELLING_CAP_WARNING = 170


def lock_sales_write(session: Session) -> None:
    connection = session.connection()
    if not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql("BEGIN IMMEDIATE")


class SaleItemNotFound(LookupError):
    pass


class SaleListingNotFound(LookupError):
    pass


class SaleListingConflict(RuntimeError):
    pass


class SaleCapExceeded(SaleListingConflict):
    pass


@dataclass(frozen=True)
class DailySalesTotal:
    activity_on: date
    total_listed_price: int
    total_price: int
    cost_covered_price: int | None
    total_cost: Decimal | None
    total_profit: Decimal | None
    listed_count: int
    listed_priced_count: int
    sold_count: int
    priced_count: int
    costed_count: int
    profit_count: int


@dataclass(frozen=True)
class OutOfStockItem:
    item_uuid: UUID
    display_name: str
    category: str | None
    icon_url: str | None
    sold_count: int
    suggested_restock_quantity: int
    last_sold_at: datetime
    last_sale_price: int | None
    current_price: Decimal | None
    recipe_cost: Decimal | None
    last_sale_profit: Decimal | None
    last_sale_roi: Decimal | None
    is_craftable: bool


@dataclass(frozen=True)
class BestSellerItem:
    item_uuid: UUID
    display_name: str
    category: str | None
    profession: str | None
    icon_url: str | None
    sold_count: int
    priced_sale_count: int
    total_revenue: int
    average_sale_price: Decimal | None
    average_days_to_sell: Decimal
    last_sold_at: datetime
    active_listing_count: int
    current_price: Decimal | None
    recipe_cost: Decimal | None
    total_profit: Decimal | None
    estimated_roi: Decimal | None
    is_craftable: bool


@dataclass(frozen=True)
class BestSellerReport:
    items: tuple[BestSellerItem, ...]
    total_sold_count: int
    priced_sale_count: int
    total_revenue: int
    average_days_to_sell: Decimal | None
    best_seller: BestSellerItem | None
    top_revenue_item: BestSellerItem | None
    top_profit_item: BestSellerItem | None


@dataclass(frozen=True)
class SaleListingFilters:
    item_uuid: UUID | None = None
    item_query: str = ""
    category: str = ""
    minimum_price: int | None = None
    maximum_price: int | None = None
    minimum_profit: Decimal | None = None
    maximum_profit: Decimal | None = None
    date_from: date | None = None
    date_to: date | None = None
    display_timezone: tzinfo = UTC


@dataclass(frozen=True)
class ActivePriceReview:
    age_days: int
    suggested_price: int
    suggestion_basis: Literal["completed_sales_median", "standard_markdown"]
    completed_sale_count: int


@dataclass(frozen=True)
class PriceReviewListing:
    listing: SaleListingResponse
    age_days: int
    current_price: CurrentPriceResponse | None
    suggestion: ActivePriceReview | None

    @property
    def suggested_profit(self) -> Decimal | None:
        if self.suggestion is None or self.listing.recipe_cost is None:
            return None
        return self.suggestion.suggested_price - self.listing.recipe_cost


@dataclass
class _DailySalesAccumulator:
    total_listed_price: int = 0
    total_price: int = 0
    cost_covered_price: int = 0
    total_cost: Decimal = Decimal(0)
    total_profit: Decimal = Decimal(0)
    listed_count: int = 0
    listed_priced_count: int = 0
    sold_count: int = 0
    priced_count: int = 0
    costed_count: int = 0
    profit_count: int = 0


@dataclass
class _BestSellerAccumulator:
    sold_count: int = 0
    priced_sale_count: int = 0
    total_revenue: int = 0
    profit_count: int = 0
    total_profit: Decimal = Decimal(0)
    total_seconds_to_sell: Decimal = Decimal(0)


class SalesService:
    def __init__(self, session: Session, market_context: str) -> None:
        self._session = session
        self._market_context = market_context
        self._catalog = CatalogRepository(session)
        self._sales = SalesRepository(session)
        self.evidence = ListingEvidence(session) if market_context == TAL_KASHA else None

    def item_choices(
        self,
        query: str = "",
        *,
        category: str = "",
        limit: int | None = None,
        selected_uuid: UUID | None = None,
    ) -> list[SaleItemChoiceResponse]:
        items = self._catalog.search(query, limit=limit, category=category)
        if selected_uuid is not None and all(item.uuid != selected_uuid for item in items):
            selected = self._catalog.get_by_uuid(selected_uuid)
            if selected is not None:
                items = [selected, *items]
        sold_prices: dict[int, list[int]] = defaultdict(list)
        for item_id, asking_price in self._sales.sold_prices({item.id for item in items}):
            sold_prices[item_id].append(asking_price)
        return [
            SaleItemChoiceResponse(
                uuid=item.uuid,
                display_name=item.display_name,
                category=item.category,
                category_key=("" if item.category is None else normalize_item_name(item.category)),
                icon_url=_icon_url(item),
                suggested_price=_median_price(sold_prices[item.id]),
                sold_count=len(sold_prices[item.id]),
            )
            for item in items
        ]

    def item_categories(self) -> list[str]:
        return self._catalog.categories()

    def item_name(self, item_uuid: UUID) -> str | None:
        return self._catalog.name_for_uuid(item_uuid)

    def active(
        self,
        sort_field: SaleSortField = "started",
        sort_direction: SaleSortDirection = "desc",
        filters: SaleListingFilters | None = None,
    ) -> list[SaleListingResponse]:
        listings = self._responses(self._sales.active())
        listings = _filter_listings(listings, filters, use_sold_date=False)
        return _sort_listings(listings, sort_field, sort_direction)

    def active_count(self) -> int:
        return self._sales.active_count()

    def require_listing_capacity(self, quantity: int) -> None:
        if self._market_context != TAL_KASHA:
            return
        lock_sales_write(self._session)
        if self.active_count() + quantity > SELLING_CAP:
            raise SaleCapExceeded(
                f"The requested listings would exceed {SELLING_CAP} selling slots."
            )

    def active_total_price(self) -> int:
        return self._sales.active_total_price()

    def price_review_listings(
        self,
        *,
        as_of: datetime,
        display_timezone: tzinfo,
        sort_field: PriceReviewSortField = "name",
        sort_direction: SaleSortDirection = "asc",
    ) -> list[PriceReviewListing]:
        review_date = _as_utc(as_of).astimezone(display_timezone).date()
        due: list[tuple[SaleListingResponse, int]] = []
        for listing in self.active(sort_field="started", sort_direction="asc"):
            started = listing.relisted_at or listing.selling_started_at
            age_days = (review_date - started.astimezone(display_timezone).date()).days
            if age_days >= ACTIVE_PRICE_REVIEW_DAYS and (
                listing.price_review_snoozed_until is None
                or listing.price_review_snoozed_until <= _as_utc(as_of)
            ):
                due.append((listing, age_days))
        if not due:
            return []
        item_ids = dict(
            self._session.execute(
                select(Item.uuid, Item.id).where(
                    Item.uuid.in_({listing.item_uuid for listing, _ in due}),
                    active_catalog_item_clause(Item),
                )
            )
            .tuples()
            .all()
        )
        due = [(listing, age) for listing, age in due if listing.item_uuid in item_ids]
        suggestions = self.active_price_reviews(
            [listing for listing, _ in due],
            as_of=as_of,
            display_timezone=display_timezone,
        )
        for listing, _ in due:
            suggestion = suggestions.get(listing.uuid)
            if suggestion is not None and suggestion.suggested_price >= 1_000:
                rounded_price = (suggestion.suggested_price + 500) // 1_000 * 1_000
                maximum_price = (listing.asking_price - 1) // 1_000 * 1_000
                suggestions[listing.uuid] = replace(
                    suggestion, suggested_price=min(rounded_price, maximum_price)
                )
        prices = PriceService(self._session, self._market_context).current_for_items(
            set(item_ids.values())
        )
        rows = [
            PriceReviewListing(
                listing=listing,
                age_days=age_days,
                current_price=prices.get(item_ids[listing.item_uuid]),
                suggestion=suggestions.get(listing.uuid),
            )
            for listing, age_days in due
        ]

        def sort_value(row: PriceReviewListing):
            return {
                "name": row.listing.display_name.casefold(),
                "age": row.age_days,
                "price": row.listing.asking_price,
                "cost": row.listing.recipe_cost,
                "profit": row.listing.profit,
                "suggested": None if row.suggestion is None else row.suggestion.suggested_price,
                "started": row.listing.selling_started_at,
                "relisted": row.listing.relisted_at,
            }[sort_field]

        # Keep missing prices, costs, and dates last in either direction.
        present = [row for row in rows if sort_value(row) is not None]
        missing = [row for row in rows if sort_value(row) is None]
        return sorted(present, key=sort_value, reverse=sort_direction == "desc") + missing

    def snooze_price_review(
        self, listing_uuid: UUID, *, as_of: datetime, display_timezone: tzinfo
    ) -> datetime:
        listing = self._sales.get_by_uuid(listing_uuid)
        if listing is None or self._catalog.get_by_uuid(listing.item.uuid) is None:
            raise SaleListingNotFound(str(listing_uuid))
        response = _response(listing, None)
        now = _as_utc(as_of)
        started = response.relisted_at or response.selling_started_at
        age = (
            now.astimezone(display_timezone).date() - started.astimezone(display_timezone).date()
        ).days
        if response.date_sold is not None or age < ACTIVE_PRICE_REVIEW_DAYS:
            raise SaleListingConflict("Only listings due for price review can be snoozed.")
        until = now + timedelta(days=PRICE_REVIEW_SNOOZE_DAYS)
        if not self._sales.snooze_price_review(
            listing_uuid,
            until=until,
            as_of=now,
            expected_price_observation_id=listing.price_observation_id,
        ):
            self._session.rollback()
            raise SaleListingConflict("The listing was changed or is already snoozed.")
        self._session.commit()
        return until

    def active_price_reviews(
        self,
        listings: list[SaleListingResponse],
        *,
        as_of: datetime,
        display_timezone: tzinfo,
        review_after_days: int = ACTIVE_PRICE_REVIEW_DAYS,
    ) -> dict[UUID, ActivePriceReview]:
        if not listings:
            return {}
        item_ids_by_uuid = dict(
            self._session.execute(
                select(Item.uuid, Item.id).where(
                    Item.uuid.in_({listing.item_uuid for listing in listings})
                )
            )
            .tuples()
            .all()
        )
        sold_prices: dict[int, list[int]] = defaultdict(list)
        for item_id, asking_price in self._sales.sold_prices():
            sold_prices[item_id].append(asking_price)

        review_date = _as_utc(as_of).astimezone(display_timezone).date()
        reviews: dict[UUID, ActivePriceReview] = {}
        for listing in listings:
            if (
                listing.price_review_snoozed_until is not None
                and listing.price_review_snoozed_until > _as_utc(as_of)
            ):
                continue
            if listing.asking_price is None or listing.asking_price <= 1:
                continue
            review_started_at = listing.relisted_at or listing.selling_started_at
            started_date = review_started_at.astimezone(display_timezone).date()
            age_days = max((review_date - started_date).days, 0)
            if age_days < review_after_days:
                continue

            markdown_price = max(
                1,
                listing.asking_price * (100 - ACTIVE_PRICE_MARKDOWN_PERCENT) // 100,
            )
            markdown_price = min(markdown_price, listing.asking_price - 1)
            item_sold_prices = sold_prices[item_ids_by_uuid[listing.item_uuid]]
            median_price = _median_price(item_sold_prices)
            if median_price is not None and median_price < markdown_price:
                suggested_price = median_price
                suggestion_basis = "completed_sales_median"
            else:
                suggested_price = markdown_price
                suggestion_basis = "standard_markdown"
            reviews[listing.uuid] = ActivePriceReview(
                age_days=age_days,
                suggested_price=suggested_price,
                suggestion_basis=suggestion_basis,
                completed_sale_count=len(item_sold_prices),
            )
        return reviews

    def sold(
        self,
        sort_field: SaleSortField = "sold",
        sort_direction: SaleSortDirection = "desc",
        filters: SaleListingFilters | None = None,
        *,
        listings: list[SaleListingResponse] | None = None,
    ) -> list[SaleListingResponse]:
        if listings is None:
            listings = self._responses(self._sales.sold())
        listings = _filter_listings(listings, filters, use_sold_date=True)
        return _sort_listings(listings, sort_field, sort_direction)

    def out_of_stock(self, display_timezone: tzinfo = UTC) -> list[OutOfStockItem]:
        active_item_ids = {listing.item_id for listing in self._sales.active()}
        sold_listings_by_item: dict[int, list[SaleListing]] = defaultdict(list)
        latest_sold_by_item: dict[int, SaleListing] = {}
        sold_listings = self._sales.sold()
        for listing in sold_listings:
            sold_listings_by_item[listing.item_id].append(listing)
            latest_sold_by_item.setdefault(listing.item_id, listing)

        sales_activity_dates = sorted(
            {
                _as_utc(listing.date_sold).astimezone(display_timezone).date()
                for listing in sold_listings
                if listing.date_sold is not None
            }
        )

        out_of_stock_listings = [
            listing
            for item_id, listing in latest_sold_by_item.items()
            if item_id not in active_item_ids
        ]
        if not out_of_stock_listings:
            return []

        item_ids = [listing.item_id for listing in out_of_stock_listings]
        current_recipe_costs = self._recipe_costs(out_of_stock_listings)
        listing_responses = [
            _response(listing, current_recipe_costs.get(listing.item_id))
            for listing in out_of_stock_listings
        ]
        current_prices = PriceService(self._session, self._market_context).current_for_items(
            item_ids
        )
        craftable_item_ids = set(
            self._session.scalars(
                select(Recipe.crafted_item_id)
                .where(Recipe.crafted_item_id.in_(item_ids), recipe_dataset_clause())
                .distinct()
            )
        )
        results: list[OutOfStockItem] = []
        for listing, response in zip(out_of_stock_listings, listing_responses, strict=True):
            if response.date_sold is None:  # pragma: no cover - sold query guarantees a date
                continue
            current_price = current_prices.get(listing.item_id)
            last_sale_roi = (
                None
                if response.profit is None
                or response.recipe_cost is None
                or response.recipe_cost == 0
                else response.profit / response.recipe_cost
            )
            results.append(
                OutOfStockItem(
                    item_uuid=response.item_uuid,
                    display_name=response.display_name,
                    category=response.category,
                    icon_url=response.icon_url,
                    sold_count=len(sold_listings_by_item[listing.item_id]),
                    suggested_restock_quantity=_suggested_restock_quantity(
                        sold_listings_by_item[listing.item_id],
                        sales_activity_dates,
                        display_timezone,
                    ),
                    last_sold_at=response.date_sold,
                    last_sale_price=response.asking_price,
                    current_price=(None if current_price is None else current_price.unit_price),
                    recipe_cost=response.recipe_cost,
                    last_sale_profit=response.profit,
                    last_sale_roi=last_sale_roi,
                    is_craftable=listing.item_id in craftable_item_ids,
                )
            )
        return sorted(
            results,
            key=lambda item: (
                item.last_sale_profit is None,
                Decimal(0) if item.last_sale_profit is None else -item.last_sale_profit,
                -item.last_sold_at.timestamp(),
                item.display_name.casefold(),
            ),
        )

    def best_sellers(self) -> BestSellerReport:
        sold_listings = self._sales.sold()
        if not sold_listings:
            return BestSellerReport((), 0, 0, 0, None, None, None, None)

        active_counts: dict[int, int] = defaultdict(int)
        for listing in self._sales.active():
            active_counts[listing.item_id] += 1

        totals: dict[int, _BestSellerAccumulator] = {}
        latest_sold_by_item: dict[int, SaleListing] = {}
        sold_responses = {response.uuid: response for response in self._responses(sold_listings)}
        for listing in sold_listings:
            if listing.date_sold is None:  # pragma: no cover - sold query guarantees a date
                continue
            latest_sold_by_item.setdefault(listing.item_id, listing)
            item_total = totals.setdefault(listing.item_id, _BestSellerAccumulator())
            item_total.sold_count += 1
            item_total.total_seconds_to_sell += Decimal(
                str(
                    (
                        _as_utc(listing.date_sold) - _as_utc(listing.selling_started_at)
                    ).total_seconds()
                )
            )
            if listing.asking_price is not None:
                item_total.priced_sale_count += 1
                item_total.total_revenue += listing.asking_price
            profit = sold_responses[listing.uuid].profit
            if profit is not None:
                item_total.profit_count += 1
                item_total.total_profit += profit

        item_ids = list(latest_sold_by_item)
        current_prices = PriceService(self._session, self._market_context).current_for_items(
            item_ids
        )
        recipe_costs = self._recipe_costs(list(latest_sold_by_item.values()))
        latest_recipes = self._catalog.latest_recipes_for_item_ids(set(item_ids))

        items: list[BestSellerItem] = []
        for item_id, listing in latest_sold_by_item.items():
            if listing.date_sold is None:  # pragma: no cover - sold query guarantees a date
                continue
            item_total = totals[item_id]
            current = current_prices.get(item_id)
            current_price = None if current is None else current.unit_price
            recipe_cost = recipe_costs.get(item_id)
            estimated_profit_per_item = (
                None
                if current_price is None or recipe_cost is None
                else current_price - recipe_cost
            )
            estimated_roi = (
                None
                if estimated_profit_per_item is None or recipe_cost is None or recipe_cost == 0
                else estimated_profit_per_item / recipe_cost
            )
            items.append(
                BestSellerItem(
                    item_uuid=listing.item.uuid,
                    display_name=listing.item.display_name,
                    category=listing.item.category,
                    profession=(
                        None
                        if item_id not in latest_recipes
                        else latest_recipes[item_id].profession
                    ),
                    icon_url=_icon_url(listing.item),
                    sold_count=item_total.sold_count,
                    priced_sale_count=item_total.priced_sale_count,
                    total_revenue=item_total.total_revenue,
                    average_sale_price=(
                        None
                        if not item_total.priced_sale_count
                        else Decimal(item_total.total_revenue)
                        / Decimal(item_total.priced_sale_count)
                    ),
                    average_days_to_sell=(
                        item_total.total_seconds_to_sell
                        / Decimal(86_400)
                        / Decimal(item_total.sold_count)
                    ),
                    last_sold_at=_as_utc(listing.date_sold),
                    active_listing_count=active_counts[item_id],
                    current_price=current_price,
                    recipe_cost=recipe_cost,
                    total_profit=(None if not item_total.profit_count else item_total.total_profit),
                    estimated_roi=estimated_roi,
                    is_craftable=item_id in latest_recipes,
                )
            )

        items.sort(
            key=lambda item: (
                -item.sold_count,
                -item.total_revenue,
                item.display_name.casefold(),
            )
        )
        total_sold_count = sum(item.sold_count for item in items)
        priced_sale_count = sum(item.priced_sale_count for item in items)
        total_revenue = sum(item.total_revenue for item in items)
        total_seconds_to_sell = sum(
            (totals[item_id].total_seconds_to_sell for item_id in latest_sold_by_item),
            start=Decimal(0),
        )
        top_revenue_item = (
            None
            if not priced_sale_count
            else min(
                items,
                key=lambda item: (
                    -item.total_revenue,
                    -item.sold_count,
                    item.display_name.casefold(),
                ),
            )
        )
        profit_items = [item for item in items if item.total_profit is not None]
        top_profit_item = (
            None
            if not profit_items
            else min(
                profit_items,
                key=lambda item: (
                    -item.total_profit,
                    -item.sold_count,
                    item.display_name.casefold(),
                ),
            )
        )
        return BestSellerReport(
            items=tuple(items),
            total_sold_count=total_sold_count,
            priced_sale_count=priced_sale_count,
            total_revenue=total_revenue,
            average_days_to_sell=(
                total_seconds_to_sell / Decimal(86_400) / Decimal(total_sold_count)
            ),
            best_seller=items[0],
            top_revenue_item=top_revenue_item,
            top_profit_item=top_profit_item,
        )

    def daily_totals(
        self,
        display_timezone: tzinfo,
        listings: list[SaleListingResponse] | None = None,
    ) -> list[DailySalesTotal]:
        totals: dict[date, _DailySalesAccumulator] = {}
        for selling_started_at, asking_price in self._sales.listing_activity():
            listed_on = _as_utc(selling_started_at).astimezone(display_timezone).date()
            daily = totals.setdefault(listed_on, _DailySalesAccumulator())
            daily.listed_count += 1
            if asking_price is not None:
                daily.total_listed_price += asking_price
                daily.listed_priced_count += 1
        for listing in listings if listings is not None else self.sold("sold", "asc"):
            if listing.date_sold is None:  # pragma: no cover - sold query guarantees a date
                continue
            sold_on = listing.date_sold.astimezone(display_timezone).date()
            daily = totals.setdefault(sold_on, _DailySalesAccumulator())
            daily.sold_count += 1
            if listing.asking_price is not None:
                daily.total_price += listing.asking_price
                daily.priced_count += 1
            if listing.profit is not None:
                if listing.asking_price is None or listing.recipe_cost is None:
                    raise ValueError("known sale profit requires both price and recipe cost")
                daily.cost_covered_price += listing.asking_price
                daily.total_cost += listing.recipe_cost
                daily.costed_count += 1
                daily.total_profit += listing.profit
                daily.profit_count += 1
        return [
            DailySalesTotal(
                activity_on=activity_on,
                total_listed_price=values.total_listed_price,
                total_price=values.total_price,
                cost_covered_price=(None if not values.costed_count else values.cost_covered_price),
                total_cost=(None if not values.costed_count else values.total_cost),
                total_profit=(None if not values.profit_count else values.total_profit),
                listed_count=values.listed_count,
                listed_priced_count=values.listed_priced_count,
                sold_count=values.sold_count,
                priced_count=values.priced_count,
                costed_count=values.costed_count,
                profit_count=values.profit_count,
            )
            for activity_on, values in sorted(totals.items())
        ]

    def start(self, command: SaleListingCreate) -> SaleListingResponse:
        return self.start_many([command])[0]

    def start_many(self, commands: list[SaleListingCreate]) -> list[SaleListingResponse]:
        listings = self.create_listings_at(
            commands,
            selling_started_at=datetime.now(UTC),
            source="manual",
            capture_uuid=None,
        )
        self._session.commit()
        return self._responses(listings)

    def create_listings_at(
        self,
        commands: list[SaleListingCreate],
        *,
        selling_started_at: datetime,
        source: str,
        capture_uuid: UUID | None,
        record_observations: bool = True,
    ) -> list[SaleListing]:
        if not commands:
            return []
        if self.evidence:
            lock_sales_write(self._session)
        self.require_listing_capacity(len(commands))
        if not source.strip():
            raise ValueError("sale listing source must not be empty")
        item_uuids = list(dict.fromkeys(command.item_uuid for command in commands))
        item_ids = {
            item_uuid: item_id
            for item_uuid, item_id in self._session.execute(
                select(Item.uuid, Item.id).where(
                    Item.uuid.in_(item_uuids),
                    active_catalog_item_clause(Item),
                )
            )
        }
        missing_item_uuids = [item_uuid for item_uuid in item_uuids if item_uuid not in item_ids]
        if missing_item_uuids:
            raise SaleItemNotFound(str(missing_item_uuids[0]))

        resolved_started_at = _as_utc(selling_started_at)
        captured_at = datetime.now(UTC)
        snapshots = {}
        comparables = {}
        if self.evidence:
            recipes, prices = self.evidence.cost_inputs(set(item_ids.values()), captured_at)
        listings: list[SaleListing] = []
        for command in commands:
            item_id = item_ids[command.item_uuid]
            observation = (
                self._new_price_observation(
                    item_id, command.asking_price, resolved_started_at, source=source
                )
                if record_observations
                else None
            )
            listing = SaleListing(
                item_id=item_id,
                price_observation=observation,
                lot_quantity=1,
                asking_price=command.asking_price,
                selling_started_at=resolved_started_at,
                listing_source=source,
                listing_capture_uuid=capture_uuid,
            )
            self._session.add(listing)
            listings.append(listing)
            if self.evidence:
                key = item_id, tuple(sorted(command.actual_ingredient_prices.items()))
                if key not in snapshots:
                    detail = self.evidence.breakdown(
                        recipes.get(item_id), prices, command.actual_ingredient_prices
                    )
                    snapshots[key] = self.evidence.snapshot(item_id, detail, captured_at)
                ask_key = (
                    item_id,
                    command.lowest_ask,
                    command.roll_label,
                    command.ask_observed_at,
                    command.ask_source,
                )
                if ask_key not in comparables:
                    comparables[ask_key] = self.evidence.comparable(
                        item_id, command, captured_at, command.roll_label
                    )
                # Assign the durable listing identity before adding its first event.
                listing.uuid = uuid4()
                self.evidence.append(
                    listing,
                    "listed",
                    resolved_started_at,
                    roll=command.roll_label,
                    snapshot=snapshots[key],
                    comparable=comparables[ask_key],
                )
        self._session.flush()
        return listings

    def duplicate(self, listing_uuid: UUID) -> SaleListingResponse:
        if self.evidence:
            lock_sales_write(self._session)
        self.require_listing_capacity(1)
        original = self._sales.get_by_uuid(listing_uuid)
        if original is None:
            raise SaleListingNotFound(str(listing_uuid))
        duplicate = SaleListing(
            item_id=original.item_id,
            lot_quantity=1,
            asking_price=original.asking_price,
            selling_started_at=datetime.now(UTC),
            listing_source="manual",
        )
        self._session.add(duplicate)
        if self.evidence:
            now = duplicate.selling_started_at
            recipes, prices = self.evidence.cost_inputs({duplicate.item_id}, now)
            detail = self.evidence.breakdown(recipes.get(duplicate.item_id), prices, {})
            snapshot = self.evidence.snapshot(duplicate.item_id, detail, now)
            duplicate.uuid = uuid4()
            self.evidence.append(duplicate, "listed", now, snapshot=snapshot)
        self._session.commit()
        return self._responses([self._sales.get_by_uuid(duplicate.uuid) or duplicate])[0]

    def delete(self, listing_uuid: UUID) -> SaleListingResponse:
        if self.evidence:
            lock_sales_write(self._session)
        listing = self._sales.get_by_uuid(listing_uuid)
        if listing is None:
            raise SaleListingNotFound(str(listing_uuid))
        response = self._responses([listing])[0]
        self.record_lifecycle([listing], "withdrawn")
        self._session.delete(listing)
        self._session.commit()
        return response

    def reprice_candidates(self, listing_uuid: UUID, apply_to_same_item: bool = False):
        existing = self._sales.get_by_uuid(listing_uuid)
        if existing is None:
            raise SaleListingNotFound(str(listing_uuid))
        if existing.date_sold is not None:
            raise SaleListingConflict(str(listing_uuid))
        return (
            self._sales.active_for_item_ids({existing.item_id})
            if apply_to_same_item
            else [existing]
        )

    def update_price(
        self,
        listing_uuid: UUID,
        command: SalePriceUpdate,
        *,
        apply_to_same_item: bool = False,
        commit: bool = True,
    ) -> SaleListingResponse:
        lock_sales_write(self._session)
        listings = self.reprice_candidates(listing_uuid, apply_to_same_item)
        if self.evidence and apply_to_same_item and (command.lowest_ask or command.roll_label):
            raise ValueError(
                "Record comparable asks and rolls one listing at a time when repricing."
            )
        self.reprice_selected([(listing, command) for listing in listings])
        if commit:
            self._session.commit()
        listing = next(row for row in listings if row.uuid == listing_uuid)
        return self._responses([listing])[0]

    def reprice_selected(self, changes: list[tuple[SaleListing, SalePriceUpdate]]) -> None:
        """Apply selected reprices in the caller's locked write transaction."""
        observed_at = datetime.now(UTC)
        latest = self.evidence.latest([row.uuid for row, _ in changes]) if self.evidence else {}
        for selected, command in changes:
            previous_price = selected.asking_price
            prior = latest.get(selected.uuid)
            observation = self._new_price_observation(
                selected.item_id, command.asking_price, observed_at
            )
            if not self._sales.update_price(selected.uuid, command.asking_price, observation.id):
                self._session.rollback()
                raise SaleListingConflict(str(selected.uuid))
            selected.asking_price = command.asking_price
            selected.price_observation = observation
            if self.evidence:
                roll = command.roll_label or (prior.roll_label if prior else None)
                comparable = self.evidence.comparable(selected.item_id, command, observed_at, roll)
                self.evidence.append(
                    selected,
                    "repriced" if previous_price != command.asking_price else "relisted",
                    observed_at,
                    prior=prior,
                    previous_price=previous_price,
                    roll=roll,
                    comparable=comparable,
                )

    def record_lifecycle(self, listings: list[SaleListing], kind: str) -> None:
        if self.evidence:
            when = datetime.now(UTC)
            latest = self.evidence.latest([row.uuid for row in listings])
            for row in listings:
                self.evidence.append(row, kind, when, prior=latest.get(row.uuid))

    def active_counts_by_item(self) -> dict[UUID, int]:
        return self._sales.active_counts_by_item()

    def _new_price_observation(
        self,
        item_id: int,
        total_price: int,
        observed_at: datetime,
        *,
        source: str = "manual",
    ) -> PriceObservation:
        observation = PriceObservation(
            item_id=item_id,
            lot_quantity=1,
            total_price=total_price,
            observed_at=observed_at,
            market_context=self._market_context,
            source=source,
            observed_by_contributor=source in OBSERVED_PRICE_SOURCES,
        )
        self._session.add(observation)
        self._session.flush()
        return observation

    def mark_sold(self, listing_uuid: UUID) -> SaleListingResponse:
        try:
            listings = self.mark_listings_sold_at(
                [listing_uuid],
                sold_at=datetime.now(UTC),
                source="manual",
                capture_uuid=None,
            )
        except (SaleListingNotFound, SaleListingConflict):
            self._session.rollback()
            raise
        self._session.commit()
        return self._responses(listings)[0]

    def mark_sold_many(self, listing_uuids: list[UUID]) -> list[SaleListingResponse]:
        try:
            listings = self.mark_listings_sold_at(
                listing_uuids,
                sold_at=datetime.now(UTC),
                source="manual",
                capture_uuid=None,
            )
        except (SaleListingNotFound, SaleListingConflict):
            self._session.rollback()
            raise
        self._session.commit()
        return self._responses(listings)

    def mark_listings_sold_at(
        self,
        listing_uuids: list[UUID],
        *,
        sold_at: datetime,
        source: str,
        capture_uuid: UUID | None,
        asking_prices: dict[UUID, int] | None = None,
        sale_observations: dict[UUID, PriceObservation] | None = None,
        approximate: bool = False,
        sold_after: datetime | None = None,
    ) -> list[SaleListing]:
        if not source.strip():
            raise ValueError("sale source must not be empty")
        if self.evidence:
            lock_sales_write(self._session)
        listings = self._selected_listings(listing_uuids)
        if any(listing.date_sold is not None for listing in listings):
            raise SaleListingConflict("only active listings can be marked as sold")
        resolved_sold_at = _as_utc(sold_at)
        if any(resolved_sold_at < _as_utc(listing.selling_started_at) for listing in listings):
            raise SaleListingConflict("sale timestamp is before the listing start")
        if sold_after is not None and _as_utc(sold_after) > resolved_sold_at:
            raise ValueError("The start of the sale window must precede the recorded sale.")
        if self.evidence and resolved_sold_at > datetime.now(UTC):
            raise ValueError("A sale cannot be recorded in the future.")
        latest = self.evidence.latest([row.uuid for row in listings]) if self.evidence else {}
        selected_uuids = {listing.uuid for listing in listings}
        price_corrections = asking_prices or {}
        if unexpected_uuids := set(price_corrections) - selected_uuids:
            raise SaleListingConflict(
                f"price correction refers to an unselected listing: {next(iter(unexpected_uuids))}"
            )
        if any(price <= 0 for price in price_corrections.values()):
            raise ValueError("corrected sale prices must be positive")
        for listing in listings:
            asking_price = price_corrections.get(listing.uuid)
            if asking_price is None or asking_price == listing.asking_price:
                if listing.asking_price is not None:
                    observation = self._new_price_observation(
                        listing.item_id,
                        listing.asking_price,
                        resolved_sold_at,
                        source="sale_completed",
                    )
                    if sale_observations is not None:
                        sale_observations[listing.uuid] = observation
                continue
            observation = self._new_price_observation(
                listing.item_id,
                asking_price,
                resolved_sold_at,
                source=source,
            )
            if not self._sales.update_price(
                listing.uuid,
                asking_price,
                observation.id,
            ):
                raise SaleListingConflict("selected listing changed before its price was corrected")
            listing.asking_price = asking_price
            listing.price_observation = observation
        frozen = {
            key: snapshot_response(row.cost_snapshot)
            if _as_utc(row.cost_snapshot.captured_at) <= resolved_sold_at
            else None
            for key, row in latest.items()
            if row.cost_snapshot
        }
        recipe_costs_at_sale = self._recipe_costs_at(
            [row for row in listings if row.uuid not in frozen],
            {listing.uuid: resolved_sold_at for listing in listings},
        )
        recipe_costs_at_sale.update(
            {
                key: Decimal(cost["unit_cost"]) if cost and cost["unit_cost"] is not None else None
                for key, cost in frozen.items()
            }
        )
        if self._sales.mark_sold_many(
            recipe_costs_at_sale,
            resolved_sold_at,
            sale_source=source,
            sale_capture_uuid=capture_uuid,
        ) != len(listings):
            raise SaleListingConflict("selected listings changed before they were updated")
        if self.evidence:
            for listing in listings:
                window_start = None
                if approximate or sold_after is not None:
                    listed_at = _as_utc(listing.selling_started_at)
                    window_start = max(listed_at, _as_utc(sold_after)) if sold_after else listed_at
                self.evidence.append(
                    listing,
                    "sold",
                    resolved_sold_at,
                    prior=latest.get(listing.uuid),
                    approximate_since=window_start,
                )
        self._session.flush()
        return self._selected_listings(listing_uuids)

    def delete_active_many(self, listing_uuids: list[UUID]) -> list[SaleListingResponse]:
        if self.evidence:
            lock_sales_write(self._session)
        listings = self._selected_listings(listing_uuids)
        if any(listing.date_sold is not None for listing in listings):
            raise SaleListingConflict("only active listings can be deleted in bulk")
        responses = self._responses(listings)
        self.record_lifecycle(listings, "withdrawn")
        for listing in listings:
            self._session.delete(listing)
        self._session.commit()
        return responses

    def reopen(self, listing_uuid: UUID) -> SaleListingResponse:
        if self.evidence:
            lock_sales_write(self._session)
        self.require_listing_capacity(1)
        if not self._sales.reopen(listing_uuid):
            self._session.rollback()
            existing = self._sales.get_by_uuid(listing_uuid)
            if existing is None:
                raise SaleListingNotFound(str(listing_uuid))
            raise SaleListingConflict(str(listing_uuid))
        listing = self._sales.get_by_uuid(listing_uuid)
        if listing is None:  # pragma: no cover - protected by successful update
            raise SaleListingNotFound(str(listing_uuid))
        self.record_lifecycle([listing], "relisted")
        self._session.commit()
        return self._responses([listing])[0]

    def _selected_listings(self, listing_uuids: list[UUID]) -> list[SaleListing]:
        unique_uuids = list(dict.fromkeys(listing_uuids))
        listings_by_uuid = {
            listing.uuid: listing for listing in self._sales.get_by_uuids(unique_uuids)
        }
        missing_uuids = [value for value in unique_uuids if value not in listings_by_uuid]
        if missing_uuids:
            raise SaleListingNotFound(str(missing_uuids[0]))
        return [listings_by_uuid[value] for value in unique_uuids]

    def _responses(self, listings: list[SaleListing]) -> list[SaleListingResponse]:
        active_listings = [listing for listing in listings if listing.date_sold is None]
        current_status: dict[int, str] = {}
        current_costs = self._recipe_costs(active_listings, status_by_item=current_status)
        sold_without_snapshot = [
            listing
            for listing in listings
            if listing.date_sold is not None and listing.recipe_cost_at_sale is None
        ]
        if self.evidence and sold_without_snapshot:
            latest = self.evidence.latest([row.uuid for row in sold_without_snapshot])
            sold_without_snapshot = [
                row
                for row in sold_without_snapshot
                if row.uuid not in latest or latest[row.uuid].cost_snapshot is None
            ]
        historical_costs = self._recipe_costs_at(
            sold_without_snapshot,
            {
                listing.uuid: _as_utc(listing.date_sold)
                for listing in sold_without_snapshot
                if listing.date_sold is not None
            },
        )
        return [
            _response(
                listing,
                (
                    current_costs.get(listing.item_id)
                    if listing.date_sold is None
                    else (
                        historical_costs.get(listing.uuid)
                        if listing.recipe_cost_at_sale is None
                        else _trim_decimal(listing.recipe_cost_at_sale)
                    )
                ),
                recipe_cost_status=current_status.get(listing.item_id)
                if listing.date_sold is None
                else None,
            )
            for listing in listings
        ]

    def _recipe_costs(
        self, listings: list[SaleListing], *, status_by_item: dict[int, str] | None = None
    ) -> dict[int, Decimal | None]:
        crafted_item_ids = {listing.item_id for listing in listings}
        return self._item_recipe_costs(crafted_item_ids, status_by_item=status_by_item)

    def review_listing_costs(
        self, item_ids: set[int]
    ) -> tuple[dict[int, Decimal | None], dict[int, tuple[str, ...]]]:
        missing: dict[int, tuple[str, ...]] = {}
        costs = self._item_recipe_costs(item_ids, missing_by_item=missing)
        return costs, missing

    def _item_recipe_costs(
        self,
        crafted_item_ids: set[int],
        *,
        status_by_item: dict[int, str] | None = None,
        missing_by_item: dict[int, tuple[str, ...]] | None = None,
    ) -> dict[int, Decimal | None]:
        if not crafted_item_ids:
            return {}
        recipes = self._session.scalars(
            select(Recipe)
            .where(
                Recipe.id.in_(
                    select(func.max(Recipe.id))
                    .where(Recipe.crafted_item_id.in_(crafted_item_ids), recipe_dataset_clause())
                    .group_by(Recipe.crafted_item_id)
                )
            )
            .options(selectinload(Recipe.ingredients))
            .order_by(Recipe.crafted_item_id, Recipe.id.desc())
        )
        latest_recipes: dict[int, Recipe] = {}
        for recipe in recipes:
            latest_recipes.setdefault(recipe.crafted_item_id, recipe)

        ingredient_item_ids = {
            ingredient.item_id
            for recipe in latest_recipes.values()
            for ingredient in recipe.ingredients
            if ingredient.item_id is not None
        }
        current_prices = PriceService(self._session, self._market_context).current_for_items(
            list(ingredient_item_ids), include_estimates=status_by_item is not None
        )
        costs: dict[int, Decimal | None] = {}
        for item_id in crafted_item_ids:
            recipe = latest_recipes.get(item_id)
            if recipe is None:
                costs[item_id] = None
                continue
            ingredient_prices = []
            statuses = set()
            missing = []
            for ingredient in recipe.ingredients:
                price = current_prices.get(ingredient.item_id) if ingredient.item_id else None
                if missing_by_item is not None and (price is None or price.is_estimated):
                    missing.append(ingredient.raw_name)
                ingredient_prices.append(
                    IngredientPrice(
                        quantity=ingredient.quantity,
                        unit_price=price.unit_price
                        if price is not None and not price.is_estimated
                        else None,
                    )
                )
                if status_by_item is not None:
                    statuses.add(price_freshness(price, datetime.now(UTC))[1])
            costs[item_id] = calculate_recipe_metrics(None, ingredient_prices).recipe_cost
            if missing_by_item is not None and missing:
                missing_by_item[item_id] = tuple(missing)
            if status_by_item is not None:
                status_by_item[item_id] = (
                    " · ".join(
                        label
                        for status, label in (
                            ("Missing price", "Missing prices"),
                            ("Estimated price", "Estimated prices excluded"),
                            ("Stale price", "Stale prices"),
                        )
                        if status in statuses
                    )
                    or "Complete"
                )
        return costs

    def _recipe_costs_at(
        self,
        listings: list[SaleListing],
        as_of_by_listing_uuid: dict[UUID, datetime],
    ) -> dict[UUID, Decimal | None]:
        if not listings:
            return {}
        crafted_item_ids = {listing.item_id for listing in listings}
        recipes_by_item: dict[int, list[Recipe]] = defaultdict(list)
        for recipe in self._session.scalars(
            select(Recipe)
            .where(
                Recipe.crafted_item_id.in_(crafted_item_ids),
                recipe_dataset_clause(current=False, verified_only=False),
            )
            .options(
                selectinload(Recipe.ingredients),
                joinedload(Recipe.source_record).joinedload(SourceRecord.import_batch),
            )
            .order_by(Recipe.crafted_item_id, Recipe.created_at, Recipe.id)
        ):
            recipes_by_item[recipe.crafted_item_id].append(recipe)

        selected_recipes: dict[UUID, Recipe | None] = {}
        for listing in listings:
            as_of = _as_utc(as_of_by_listing_uuid[listing.uuid])
            available_recipes = recipes_by_item[listing.item_id]
            recipe = next(
                (
                    recipe
                    for recipe in reversed(available_recipes)
                    if _as_utc(recipe.created_at) <= as_of
                ),
                available_recipes[-1] if available_recipes else None,
            )
            if (
                recipe is not None
                and recipe.source_record.import_batch.dataset == DOFUS_3_RECIPE_DATASET
                and recipe.verified_at is None
            ):
                recipe = None
            selected_recipes[listing.uuid] = recipe

        ingredient_item_ids = {
            ingredient.item_id
            for recipe in selected_recipes.values()
            if recipe is not None
            for ingredient in recipe.ingredients
            if ingredient.item_id is not None
        }
        price_history_by_item: dict[int, list[PriceObservation]] = defaultdict(list)
        if ingredient_item_ids:
            for observation in self._session.scalars(
                select(PriceObservation)
                .where(
                    PriceObservation.item_id.in_(ingredient_item_ids),
                    PriceObservation.market_context == self._market_context,
                    PriceObservation.invalidated_at.is_(None),
                    ~estimated_price_clause(),
                )
                .order_by(
                    PriceObservation.item_id,
                    price_source_rank().desc(),
                    PriceObservation.observed_at,
                    PriceObservation.recorded_at,
                    PriceObservation.id,
                )
            ):
                price_history_by_item[observation.item_id].append(observation)

        costs: dict[UUID, Decimal | None] = {}
        for listing in listings:
            recipe = selected_recipes[listing.uuid]
            if recipe is None:
                costs[listing.uuid] = None
                continue
            as_of = _as_utc(as_of_by_listing_uuid[listing.uuid])
            ingredient_prices: list[IngredientPrice] = []
            for ingredient in recipe.ingredients:
                candidates = (
                    candidate
                    for candidate in reversed(price_history_by_item.get(ingredient.item_id, ()))
                    if _as_utc(candidate.observed_at) <= as_of
                    and _as_utc(candidate.recorded_at) <= as_of
                )
                if self._market_context == TAL_KASHA:
                    candidates = iter(
                        ranked_prices(list(candidates), as_of, include_estimates=False)
                    )
                observation = next(candidates, None)
                ingredient_prices.append(
                    IngredientPrice(
                        quantity=ingredient.quantity,
                        unit_price=(
                            None
                            if observation is None
                            else unit_price(
                                observation.total_price,
                                observation.lot_quantity,
                            )
                        ),
                    )
                )
            costs[listing.uuid] = calculate_recipe_metrics(
                crafted_item_price=None,
                ingredients=ingredient_prices,
            ).recipe_cost
        return costs


def _trim_decimal(value: Decimal) -> Decimal:
    return value.quantize(Decimal(1)) if value == value.to_integral() else value.normalize()


def _response(
    listing: SaleListing, recipe_cost: Decimal | None, *, recipe_cost_status: str | None = None
) -> SaleListingResponse:
    profit = (
        None
        if listing.asking_price is None or recipe_cost is None
        else Decimal(listing.asking_price) - recipe_cost
    )
    selling_started_at = _as_utc(listing.selling_started_at)
    observation = listing.price_observation
    observation_time = None if observation is None else _as_utc(observation.observed_at)
    relisted_at = (
        observation_time
        if observation_time is not None and observation_time > selling_started_at
        else None
    )
    return SaleListingResponse(
        uuid=listing.uuid,
        item_uuid=listing.item.uuid,
        display_name=listing.item.display_name,
        category=listing.item.category,
        icon_url=_icon_url(listing.item),
        asking_price=listing.asking_price,
        recipe_cost=recipe_cost,
        recipe_cost_status=recipe_cost_status,
        profit=profit,
        selling_started_at=selling_started_at,
        relisted_at=relisted_at,
        date_sold=None if listing.date_sold is None else _as_utc(listing.date_sold),
        price_review_snoozed_until=(
            None
            if listing.price_review_snoozed_until is None
            else _as_utc(listing.price_review_snoozed_until)
        ),
    )


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _suggested_restock_quantity(
    sold_listings: list[SaleListing],
    sales_activity_dates: list[date],
    display_timezone: tzinfo,
) -> int:
    active_days_to_sell = 0
    for listing in sold_listings:
        if listing.date_sold is None:  # pragma: no cover - caller supplies sold listings
            continue
        started_on = _as_utc(listing.selling_started_at).astimezone(display_timezone).date()
        sold_on = _as_utc(listing.date_sold).astimezone(display_timezone).date()
        active_days_to_sell += bisect_right(
            sales_activity_dates,
            sold_on,
        ) - bisect_right(sales_activity_dates, started_on)

    average_active_days = Decimal(active_days_to_sell) / Decimal(len(sold_listings))
    if average_active_days <= 1:
        return 3
    if average_active_days <= 5:
        return 2
    return 1


def _icon_url(item: Item) -> str | None:
    return None if item.icon_source_url is None else f"/item-icons/{item.uuid}.png"


def _median_price(prices: list[int]) -> int | None:
    if not prices:
        return None
    prices = sorted(prices)
    midpoint = len(prices) // 2
    if len(prices) % 2:
        return prices[midpoint]
    return (prices[midpoint - 1] + prices[midpoint]) // 2


def _filter_listings(
    listings: list[SaleListingResponse],
    filters: SaleListingFilters | None,
    *,
    use_sold_date: bool,
) -> list[SaleListingResponse]:
    if filters is None:
        return listings
    normalized_item_query = (
        normalize_item_name(filters.item_query) if filters.item_query.strip() else ""
    )
    normalized_category = normalize_item_name(filters.category) if filters.category.strip() else ""

    def matches(listing: SaleListingResponse) -> bool:
        if filters.item_uuid is not None and listing.item_uuid != filters.item_uuid:
            return False
        if normalized_item_query and normalized_item_query not in normalize_item_name(
            listing.display_name
        ):
            return False
        if (
            normalized_category
            and normalize_item_name(listing.category or "") != normalized_category
        ):
            return False
        if filters.minimum_price is not None and (
            listing.asking_price is None or listing.asking_price < filters.minimum_price
        ):
            return False
        if filters.maximum_price is not None and (
            listing.asking_price is None or listing.asking_price > filters.maximum_price
        ):
            return False
        if filters.minimum_profit is not None and (
            listing.profit is None or listing.profit < filters.minimum_profit
        ):
            return False
        if filters.maximum_profit is not None and (
            listing.profit is None or listing.profit > filters.maximum_profit
        ):
            return False
        activity_time = listing.date_sold if use_sold_date else listing.selling_started_at
        if activity_time is None:
            return False
        activity_date = activity_time.astimezone(filters.display_timezone).date()
        if filters.date_from is not None and activity_date < filters.date_from:
            return False
        return filters.date_to is None or activity_date <= filters.date_to

    return [listing for listing in listings if matches(listing)]


def _sort_listings(
    listings: list[SaleListingResponse],
    sort_field: SaleSortField,
    sort_direction: SaleSortDirection,
) -> list[SaleListingResponse]:
    def value(listing: SaleListingResponse):
        if sort_field == "name":
            return listing.display_name.casefold()
        if sort_field == "category":
            return None if listing.category is None else listing.category.casefold()
        if sort_field == "price":
            return listing.asking_price
        if sort_field == "cost":
            return listing.recipe_cost
        if sort_field == "profit":
            return listing.profit
        if sort_field == "started":
            return listing.selling_started_at
        if sort_field == "relisted":
            return listing.relisted_at
        return listing.date_sold

    with_value = [listing for listing in listings if value(listing) is not None]
    without_value = [listing for listing in listings if value(listing) is None]
    with_value.sort(key=lambda listing: listing.display_name.casefold())
    with_value.sort(key=value, reverse=sort_direction == "desc")
    without_value.sort(key=lambda listing: listing.display_name.casefold())
    return [*with_value, *without_value]
