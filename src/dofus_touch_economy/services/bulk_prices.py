import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from dofus_touch_economy.catalog_scope import active_catalog_item_clause
from dofus_touch_economy.models import Item, PriceObservation
from dofus_touch_economy.normalization import normalize_item_name
from dofus_touch_economy.price_confidence import (
    Confidence,
    PriceSource,
    confidence_of,
    has_conflict,
    ranked_prices,
)
from dofus_touch_economy.price_sources import TAL_KASHA, is_estimated_price
from dofus_touch_economy.repositories.prices import PriceRepository
from dofus_touch_economy.schemas import CurrentPriceResponse
from dofus_touch_economy.services.pricing import PriceService
from dofus_touch_economy.services.sales import lock_sales_write

_COPIED_NAME = re.compile(r"\((.+) ×[0-9]+\)")
_PRICE = re.compile(r"(?:[0-9]{1,19}|[0-9]{1,3}(?:,[0-9]{3}){1,6})")


@dataclass(frozen=True)
class PriceChange:
    item: Item
    previous: CurrentPriceResponse | None
    kamas: int
    source: PriceSource
    assessment: Confidence | None = None
    protected: bool = False
    conflict: bool = False
    observation_uuid: UUID | None = None
    forced: bool = False


class BulkPriceService:
    def __init__(self, session: Session, market_context: str) -> None:
        self.session = session
        self.market_context = market_context

    def preview(
        self,
        pasted: str,
        *,
        source: PriceSource = "manual",
        sources: Mapping[str, PriceSource] | None = None,
        override_audit_id: UUID | None = None,
    ) -> tuple[list[PriceChange], str]:
        if override_audit_id is not None and self.market_context != TAL_KASHA:
            raise ValueError("Price overrides are available only on Tal Kasha.")
        lines = [
            (number, line.strip())
            for number, line in enumerate(pasted.splitlines(), 1)
            if line.strip()
        ]
        if not 1 <= len(lines) <= 500:
            raise ValueError("Paste from 1 to 500 price entries.")
        prices: dict[str, int] = {}
        for number, line in lines:
            name, separator, price = line.rpartition(" - ")
            if not separator or not name.strip() or not _PRICE.fullmatch(price.strip()):
                raise ValueError(f"Line {number} must use Item Name - 1234 in full kamas.")
            copied = _COPIED_NAME.fullmatch(name)
            key = normalize_item_name(copied[1] if copied else name)
            kamas = int(price.replace(",", ""))
            if not 0 < kamas <= 2**63 - 1:
                raise ValueError(f"Line {number} must have a positive whole-kama price.")
            if key in prices:
                raise ValueError(f"Line {number} repeats {name}.")
            prices[key] = kamas
        items: dict[str, list[Item]] = {}
        for item in self.session.scalars(
            select(Item).where(Item.normalized_name.in_(prices), active_catalog_item_clause(Item))
        ):
            items.setdefault(item.normalized_name, []).append(item)
        if unresolved := [name for name in prices if len(items.get(name, ())) != 1]:
            raise ValueError(
                "Use exact names that identify one catalog item. Review " + ", ".join(unresolved)
            )
        ordered_items = [items[name][0] for name in prices]
        previous = PriceService(self.session, self.market_context).current_for_items(
            [item.id for item in ordered_items], include_estimates=True
        )
        now = datetime.now(UTC)
        groups = (
            PriceRepository(self.session).observations_by_item(
                self.market_context, {item.id for item in ordered_items}
            )
            if self.market_context == TAL_KASHA
            else {}
        )
        changes = []
        for item in ordered_items:
            kamas = prices[item.normalized_name]
            origin = (sources or {}).get(item.normalized_name, source)
            current = previous.get(item.id)
            if self.market_context != TAL_KASHA:
                changes.append(PriceChange(item, current, kamas, origin))
                continue
            group = groups.get(item.id, [])
            draft = PriceObservation(
                item_id=item.id,
                market_context=self.market_context,
                source=origin,
                contributor_id=self.session.owner_id,
                observed_by_contributor=True,
                observed_at=now,
                recorded_at=now,
                lot_quantity=1,
                total_price=kamas,
                override_audit_id=override_audit_id,
            )
            if override_audit_id is not None and is_estimated_price(draft):
                raise ValueError(
                    f"{item.display_name}: a price override requires an observed source."
                )
            before = next(iter(ranked_prices(group, now, include_estimates=True)), None)
            after = ranked_prices([*group, draft], now, include_estimates=True)[0]
            changes.append(
                PriceChange(
                    item,
                    current,
                    kamas,
                    origin,
                    confidence_of(draft, group, now),
                    protected=after is not draft,
                    conflict=has_conflict(draft, before),
                    forced=override_audit_id is not None,
                )
            )
        snapshot = [
            (
                str(change.item.uuid),
                str(change.previous.observation_uuid) if change.previous else None,
                change.kamas,
                change.source,
                change.protected,
                change.conflict,
            )
            for change in changes
        ]
        payload = [self.market_context, snapshot]
        if override_audit_id is not None:
            payload.append("force")
        token = hashlib.sha256(json.dumps(payload).encode()).hexdigest()
        return changes, token

    def save(self, pasted: str, preview_token: str) -> int:
        return len(self.apply(pasted, preview_token))

    def apply(
        self,
        pasted: str,
        preview_token: str,
        *,
        commit: bool = True,
        source: PriceSource = "manual",
        sources: Mapping[str, PriceSource] | None = None,
        override_audit_id: UUID | None = None,
    ) -> list[PriceChange]:
        lock_sales_write(self.session)
        try:
            changes, token = self.preview(
                pasted, source=source, sources=sources, override_audit_id=override_audit_id
            )
            if token != preview_token:
                raise ValueError(
                    "A pasted value or current price changed. Preview the batch again."
                )
            now = datetime.now(UTC)
            observations = [
                PriceObservation(
                    item_id=change.item.id,
                    lot_quantity=1,
                    total_price=change.kamas,
                    observed_at=now,
                    recorded_at=now,
                    market_context=self.market_context,
                    source=change.source,
                    observed_by_contributor=True,
                    override_audit_id=override_audit_id,
                )
                for change in changes
            ]
            self.session.add_all(observations)
            self.session.flush()
            changes = [
                replace(change, observation_uuid=observation.uuid)
                for change, observation in zip(changes, observations, strict=True)
            ]
            if commit:
                self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        return changes
