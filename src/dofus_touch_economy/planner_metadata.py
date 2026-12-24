"""Build planner metadata from artifacts belonging to one pinned release."""

import argparse
import hashlib
import json
from pathlib import Path

from dofus_touch_economy.dofus_sync import _rows, load_dofus_release


def build(source: Path, output_directory: Path) -> Path:
    release = load_dofus_release(source)
    manifest = json.loads((source / "release.json").read_bytes())
    digests = {asset["name"]: asset.get("digest") for asset in manifest["assets"]}

    def asset(name: str):
        contents = (source / name).read_bytes()
        if digests.get(name) != f"sha256:{hashlib.sha256(contents).hexdigest()}":
            raise ValueError(f"{name} does not match the pinned release")
        return json.loads(contents)

    items_payload = asset("items.json")
    raw_items = {
        row["id"]: row
        for class_name in ("ItemData", "WeaponData")
        for row in _rows(items_payload, class_name)
    }
    bosses = {
        boss
        for row in _rows(asset("dungeons.json"), "DungeonData")
        for boss in row["bosses"]["Array"]
    }
    requirements = {}
    for recipe in release.recipes:
        item_id = recipe["resultId"]
        raw_item = raw_items[item_id]
        ratio = raw_item["craftXpRatio"]
        if type(ratio) is not int or ratio < -1:
            raise ValueError(f"Invalid craft XP ratio for item {item_id}")
        requirements[str(item_id)] = {
            "xp_ratio": 100 if ratio == -1 else ratio,
            # The ordinary equipment criterion applies to the Tal Kasha catalog.
            # A different or additional condition requires in-game confirmation.
            "restricted": raw_item.get("craftFeasibleCriterion") not in (None, "", "SC!5|ST!5")
            or bool(raw_item.get("craftConditionalCriterion")),
        }

    resources = [
        item_id for item_id, row in release.items.items() if row["type"]["categoryId"] == 2
    ]
    boss_drops = [
        item_id
        for item_id, row in release.items.items()
        if bosses.intersection(row.get("dropMonsterIds") or ())
    ]
    payload = {
        "version": release.version,
        "checksum": release.checksum,
        "recipes": requirements,
        "resources": resources,
        "boss_drops": boss_drops,
    }
    output_directory.mkdir(parents=True, exist_ok=True)
    path = output_directory / f"planner-catalog-{release.version}.json"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload), encoding="utf-8")
    temporary.replace(path)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    print(build(args.source, args.output_directory))


if __name__ == "__main__":
    main()
