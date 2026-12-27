from collections import defaultdict

from sqlalchemy.orm import Session

from dofus_touch_economy.models import SaleListing
from dofus_touch_economy.normalization import normalize_item_name
from dofus_touch_economy.repositories.sales import SalesRepository
from dofus_touch_economy.services.bulk_sales import SaleLine
from dofus_touch_economy.services.listing_evidence import ListingEvidence


def preview_withdrawals(session: Session, lines: list[SaleLine]):
    by_name: dict[str, list[SaleListing]] = defaultdict(list)
    for listing in reversed(SalesRepository(session).active()):
        if listing.lot_quantity == 1:
            by_name[normalize_item_name(listing.item.display_name)].append(listing)

    reserved = set()
    rows = []
    for line in lines:
        if line.model_fields_set - {"name", "quantity", "price", "item_uuid"}:
            raise ValueError("Withdrawal lines accept only name, quantity, price, and item UUID.")
        candidates = [
            listing
            for listing in by_name[normalize_item_name(line.name)]
            if line.item_uuid is None or line.item_uuid == listing.item.uuid
        ]
        available = [
            listing
            for listing in candidates
            if listing.uuid not in reserved and listing.asking_price == line.price
        ]
        selected = []
        if not candidates:
            status = "Not found"
        elif len({listing.item_id for listing in candidates}) > 1:
            status = "Ambiguous name"
        elif not any(listing.asking_price == line.price for listing in candidates):
            status = "Price mismatch"
        else:
            status = "Matched" if len(available) >= line.quantity else "Quantity exceeds matches"
            selected = available[: line.quantity]
            reserved.update(listing.uuid for listing in selected)
        rows.append(
            {
                "line": line.model_dump(
                    mode="json", include={"name", "quantity", "price", "item_uuid"}
                ),
                "status": status,
                "available": len(available),
                "matched_count": len(selected),
                "matching": [
                    {
                        "listing_uuid": listing.uuid,
                        "item_uuid": listing.item.uuid,
                        "asking_price": listing.asking_price,
                        "listed_at": listing.selling_started_at,
                    }
                    for listing in selected
                ],
            }
        )
    ids = [match["listing_uuid"] for row in rows for match in row["matching"]]
    latest = ListingEvidence(session).latest(ids)
    return rows, ids, [latest[value].id if value in latest else None for value in ids]
