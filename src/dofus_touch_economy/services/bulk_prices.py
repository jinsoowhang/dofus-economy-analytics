import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from dofus_touch_economy.catalog_scope import active_catalog_item_clause
from dofus_touch_economy.models import Item, PriceObservation
from dofus_touch_economy.normalization import normalize_item_name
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


class BulkPriceService:
    def __init__(self, session: Session, market_context: str) -> None:
        self.session = session
        self.market_context = market_context

    def preview(self, pasted: str) -> tuple[list[PriceChange], str]:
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
        changes = [
            PriceChange(item, previous.get(item.id), prices[item.normalized_name])
            for item in ordered_items
        ]
        snapshot = [
            (
                str(change.item.uuid),
                str(change.previous.observation_uuid) if change.previous else None,
                change.kamas,
            )
            for change in changes
        ]
        token = hashlib.sha256(json.dumps([self.market_context, snapshot]).encode()).hexdigest()
        return changes, token

    def save(self, pasted: str, preview_token: str, *, commit: bool = True) -> int:
        lock_sales_write(self.session)
        try:
            changes, token = self.preview(pasted)
            if token != preview_token:
                raise ValueError(
                    "A pasted value or current price changed. Preview the batch again."
                )
            now = datetime.now(UTC)
            self.session.add_all(
                PriceObservation(
                    item_id=change.item.id,
                    lot_quantity=1,
                    total_price=change.kamas,
                    observed_at=now,
                    market_context=self.market_context,
                    source="manual",
                    observed_by_contributor=True,
                )
                for change in changes
            )
            if commit:
                self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        return len(changes)
