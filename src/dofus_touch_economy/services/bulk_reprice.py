import json
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID

from sqlalchemy.orm import Session

from dofus_touch_economy.models import SaleListing
from dofus_touch_economy.normalization import normalize_item_name
from dofus_touch_economy.repositories.sales import SalesRepository
from dofus_touch_economy.schemas import SalePriceUpdate
from dofus_touch_economy.services.bulk_sales import SaleLine
from dofus_touch_economy.services.listing_evidence import ListingEvidence


@dataclass
class RepricePreview:
    rows: list[dict]
    changes: list[tuple[SaleListing, SalePriceUpdate]]
    fingerprint: str


def preview_reprices(session: Session, lines: list[SaleLine]) -> RepricePreview:
    by_name: dict[str, list[SaleListing]] = defaultdict(list)
    names = {normalize_item_name(line.name) for line in lines}
    for listing in reversed(SalesRepository(session).active()):
        name = normalize_item_name(listing.item.display_name)
        if listing.lot_quantity == 1 and name in names:
            by_name[name].append(listing)

    reserved: set[UUID] = set()
    rows = []
    changes = []
    for line in lines:
        if line.actual_ingredient_prices:
            raise ValueError("Repricing cannot record actual ingredient costs.")
        candidates = [
            listing
            for listing in by_name[normalize_item_name(line.name)]
            if line.item_uuid is None or line.item_uuid == listing.item.uuid
        ]
        available = [listing for listing in candidates if listing.uuid not in reserved]
        selected = []
        if not candidates:
            status = "Not found"
        elif len({listing.item_id for listing in candidates}) > 1:
            status = "Ambiguous name"
        else:
            status = "Matched" if len(available) >= line.quantity else "Quantity exceeds active"
            selected = available[: line.quantity]
            command = SalePriceUpdate(
                asking_price=line.price,
                lowest_ask=line.lowest_ask,
                roll_label=line.roll_label,
                ask_observed_at=line.ask_observed_at,
                ask_source=line.ask_source,
            )
            changes.extend((listing, command) for listing in selected)
            reserved.update(listing.uuid for listing in selected)
        rows.append(
            {
                "line": line.model_dump(mode="json"),
                "status": status,
                "available": len(available),
                "matched_count": len(selected),
                "matching": [
                    {
                        "listing_uuid": listing.uuid,
                        "item_uuid": listing.item.uuid,
                        "previous_price": listing.asking_price,
                        "listed_at": listing.selling_started_at,
                    }
                    for listing in selected
                ],
            }
        )

    latest = ListingEvidence(session).latest([listing.uuid for listing, _ in changes])
    state = [
        (
            listing.price_observation_id,
            listing.price_review_snoozed_until,
            latest[listing.uuid].id if listing.uuid in latest else None,
        )
        for listing, _ in changes
    ]
    fingerprint = sha256(json.dumps([rows, state], default=str, sort_keys=True).encode())
    return RepricePreview(rows, changes, fingerprint.hexdigest())
