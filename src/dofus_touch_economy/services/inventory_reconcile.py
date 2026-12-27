import re
from collections import defaultdict
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from dofus_touch_economy.models import Item
from dofus_touch_economy.normalization import normalize_item_name
from dofus_touch_economy.repositories.sales import SalesRepository


class InventoryLine(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=250)
    quantity: int = Field(ge=0, le=10_000_000)
    item_uuid: UUID | None = None


def parse_inventory(pasted: str) -> list[InventoryLine]:
    lines = []
    for number, raw in enumerate(pasted.splitlines(), 1):
        if not raw.strip():
            continue
        match = re.fullmatch(r"(.+?)(?:\s+[×x]\s*|\s+-\s+)([0-9]{1,8})", raw.strip())
        if match is None:
            raise ValueError(f"Line {number} must use Item Name ×qty or Item Name - qty.")
        lines.append(InventoryLine(name=match[1], quantity=int(match[2])))
    if not 1 <= len(lines) <= 500:
        raise ValueError("Supply between 1 and 500 inventory lines.")
    return lines


def reconcile_inventory(session: Session, lines: list[InventoryLine]):
    names = {normalize_item_name(line.name) for line in lines}
    catalog = defaultdict(list)
    for item in session.scalars(select(Item).where(Item.normalized_name.in_(names))):
        catalog[item.normalized_name].append(item)

    active = {}
    counts = defaultdict(int)
    for listing in SalesRepository(session).active():
        active[listing.item.uuid] = listing.item
        counts[listing.item.uuid] += listing.lot_quantity

    unresolved = []
    ambiguous = set()
    seen = set()
    rows = []
    for line in lines:
        name = normalize_item_name(line.name)
        matches = [item for item in catalog[name] if line.item_uuid in (None, item.uuid)]
        if len(matches) != 1:
            unresolved.append(
                {"line": line, "status": "Ambiguous name" if matches else "Not found"}
            )
            ambiguous.add(name)
            continue
        item = matches[0]
        if item.uuid in seen:
            raise ValueError(f"Enter each item once: {line.name}")
        seen.add(item.uuid)
        rows.append(_row(item, line.quantity, counts[item.uuid]))
    rows.extend(
        _row(item, 0, counts[uuid])
        for uuid, item in active.items()
        if uuid not in seen and item.normalized_name not in ambiguous
    )
    return {
        "rows": sorted(rows, key=lambda row: (row["item"], str(row["item_uuid"]))),
        "unresolved": unresolved,
    }


def _row(item, observed, listed):
    return {
        "item": item.display_name,
        "item_uuid": item.uuid,
        "observed_quantity": observed,
        "listed_quantity": listed,
        "missing_from_listings": max(0, observed - listed),
        "extra_listings": max(0, listed - observed),
    }
