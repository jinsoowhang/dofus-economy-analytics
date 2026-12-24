"""Budgeted Tal Kasha craft sequences and market shopping lists."""

import json
import re
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from pathlib import Path
from statistics import median
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from dofus_touch_economy.dofus_sync import DATASET
from dofus_touch_economy.models import CraftingPlan, ImportBatch, Item, Recipe
from dofus_touch_economy.normalization import normalize_item_name
from dofus_touch_economy.recipe_scope import recipe_dataset_clause
from dofus_touch_economy.repositories.sales import SalesRepository
from dofus_touch_economy.services.pricing import PriceService
from dofus_touch_economy.services.recipes import _latest_recipe_catalog, recipe_profession_level

MAX_PLAN_CRAFTS = 200
XP_THRESHOLDS = tuple(10 * level * (level - 1) for level in range(1, 201))
PlanStatus = Literal["planned", "bought", "crafted", "listed"]
_SMALL_WORDS = {"and", "for", "from", "of", "the", "with"}
_WORD = re.compile(r"\b[^\W\d_]{3,}\b")


class PlannerInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    profession: str = Field(min_length=1, max_length=100)
    current_level: int = Field(ge=1, le=200)
    current_xp: int | None = Field(default=None, ge=0)
    target_level: int | None = Field(default=None, ge=1, le=200)
    budget: int = Field(ge=0, le=10**12)
    max_per_recipe: int = Field(default=3, ge=1, le=MAX_PLAN_CRAFTS)
    resources_only: bool = True
    include: str = Field(default="", max_length=4000)
    exclude: str = Field(default="", max_length=4000)
    owned: str = Field(default="", max_length=4000)

    @model_validator(mode="after")
    def validate_levels(self):
        if self.current_xp is not None and level_at(self.current_xp) != self.current_level:
            raise ValueError("Enter total profession XP consistent with the starting level.")
        if self.target_level is not None and self.target_level < self.current_level:
            raise ValueError("Target level must be at least the starting level.")
        return self


@dataclass(frozen=True)
class Ingredient:
    id: int
    name: str
    unit_price: Decimal | None
    resource: bool
    boss_drop: bool


@dataclass(frozen=True)
class Candidate:
    recipe_uuid: UUID
    item_uuid: UUID
    name: str
    level: int
    ratio: int
    ingredients: tuple[tuple[Ingredient, int], ...]
    expected_sale: Decimal | None
    restricted: bool = False

    @property
    def unit_cost(self) -> Decimal | None:
        if any(item.unit_price is None for item, _ in self.ingredients):
            return None
        return sum((item.unit_price * qty for item, qty in self.ingredients), Decimal(0))

    @property
    def margin(self) -> Decimal | None:
        cost = self.unit_cost
        return None if cost is None or self.expected_sale is None else self.expected_sale - cost

    @property
    def flags(self) -> tuple[str, ...]:
        flags = []
        if self.restricted:
            flags.append("Special crafting condition")
        if any(not item.resource for item, _ in self.ingredients):
            flags.append("Ingredient outside resource-market category")
        if self.unit_cost is None:
            flags.append("Missing ingredient price")
        if self.margin is not None and self.margin < 0:
            flags.append("Below cost")
        if any(item.boss_drop for item, _ in self.ingredients):
            flags.append("Dungeon boss drop")
        if (
            sum(
                qty for item, qty in self.ingredients if item.name.casefold().endswith(" substrate")
            )
            >= 2
        ):
            flags.append("Substrate-heavy")
        return tuple(flags)


@dataclass(frozen=True)
class CraftStep:
    recipe_uuid: UUID
    item_uuid: UUID
    name: str
    required_level: int
    quantity: int
    level_before: int
    level_after: int
    xp: int
    unit_cost: Decimal | None
    craft_cost: Decimal | None
    margin: Decimal | None
    available_now: bool
    flags: tuple[str, ...]


@dataclass(frozen=True)
class CraftPlan:
    profession: str
    version: str
    steps: list[CraftStep]
    warnings: list[tuple[str, tuple[str, ...]]]
    shopping_list: str
    missing_prices: list[str]
    leftover: list[tuple[str, int]]
    known_ingredient_cost: Decimal
    total_ingredient_cost: Decimal | None
    budget_remaining: Decimal | None
    xp_gained: int
    end_level: int
    target_reached: bool | None


def level_at(xp: int) -> int:
    return bisect_right(XP_THRESHOLDS, xp)


def estimated_xp(level: int, recipe_level: int, ratio: int) -> int:
    gap = level - recipe_level
    if not 0 <= gap <= 100:
        return 0
    return int(20 * recipe_level / (gap**1.1 / 10 + 1) * ratio / 100)


def market_list(rows: list[tuple[str, int, bool]]) -> str:
    """Group by shared searchable words, with each ingredient represented once."""
    words: dict[str, set[int]] = defaultdict(set)
    for index, (name, _, _) in enumerate(rows):
        for match in _WORD.finditer(name):
            key = match[0].casefold()
            if key not in _SMALL_WORDS:
                words[key].add(index)
    remaining = set(range(len(rows)))
    groups: list[list[tuple[str, int, bool]]] = []
    for word, members in sorted(
        words.items(), key=lambda entry: (-len(entry[1]), -len(entry[0]), entry[0])
    ):
        indexes = members & remaining
        if len(indexes) < 2:
            continue
        group = []
        for index in indexes:
            name, quantity, needs_price = rows[index]
            name = re.sub(
                rf"\b{re.escape(word)}\b", lambda m: f'"{m[0]}"', name, count=1, flags=re.I
            )
            group.append((name, quantity, needs_price))
        groups.append(sorted(group, key=lambda row: normalize_item_name(row[0])))
        remaining -= indexes

    groups.extend([rows[index]] for index in remaining)
    groups.sort(key=lambda group: normalize_item_name(group[0][0].replace('"', "")))
    return "\n".join(
        line
        for group in groups
        for name, qty, needs_price in group
        for line in (name.strip(), f"×{qty}" + (" -" if needs_price else ""))
    )


def named_quantities(value: str, *, quantities_required: bool) -> dict[str, int | None]:
    entries = {}
    for row in value.splitlines():
        if not row.strip():
            continue
        name, separator, qty = row.strip().rpartition(" - ")
        if separator:
            if not qty.isascii() or not qty.isdecimal() or len(qty) > 7 or int(qty) <= 0:
                raise ValueError(f"Enter a positive whole quantity for {name}.")
            quantity = int(qty)
        else:
            if quantities_required:
                raise ValueError("Enter each owned ingredient as Item Name - quantity.")
            name, quantity = row, None
        key = normalize_item_name(name)
        if not key or key in entries:
            raise ValueError(f"Enter each name once: {name.strip()}")
        entries[key] = quantity
    return entries


def _lookup_names(items, requested: dict) -> dict:
    by_name = defaultdict(list)
    for item in items:
        by_name[normalize_item_name(item.name)].append(item)
    unresolved = [name for name in requested if len(by_name[name]) != 1]
    if unresolved:
        raise ValueError(f"Use exact, unique catalog names for {', '.join(unresolved)}.")
    return {by_name[name][0]: value for name, value in requested.items()}


def build_plan(request: PlannerInput, version: str, candidates: list[Candidate]) -> CraftPlan:
    include = _lookup_names(
        candidates, named_quantities(request.include, quantities_required=False)
    )
    exclude = named_quantities(request.exclude, quantities_required=False)
    _lookup_names(candidates, exclude)
    ingredient_catalog = {item.id: item for recipe in candidates for item, _ in recipe.ingredients}
    owned_items = _lookup_names(
        ingredient_catalog.values(), named_quantities(request.owned, quantities_required=True)
    )
    owned = {item.id: quantity for item, quantity in owned_items.items()}
    exact = any(qty is not None for qty in include.values())
    if exact and any(qty is None for qty in include.values()):
        raise ValueError("Give a quantity for every recipe in an exact plan.")
    if include and any(normalize_item_name(recipe.name) in exclude for recipe in include):
        raise ValueError("A recipe cannot be both included and excluded.")
    goals = include if exact else {}
    if exact and sum(goals.values()) > MAX_PLAN_CRAFTS:
        raise ValueError(f"An exact plan can contain at most {MAX_PLAN_CRAFTS} crafts.")

    candidates = [
        recipe
        for recipe in candidates
        if (not include or recipe in include) and normalize_item_name(recipe.name) not in exclude
    ]
    warnings = {recipe: recipe.flags for recipe in candidates}
    eligible = [
        recipe
        for recipe in candidates
        if not recipe.restricted
        and (not request.resources_only or all(item.resource for item, _ in recipe.ingredients))
        and (
            exact
            or (recipe.unit_cost is not None and (recipe.margin is None or recipe.margin >= 0))
        )
    ]
    if exact and len(eligible) != len(goals):
        raise ValueError(
            "An exact recipe needs a resource outside the market or has a crafting condition."
        )

    start_xp = (
        request.current_xp
        if request.current_xp is not None
        else XP_THRESHOLDS[request.current_level - 1]
    )
    xp = start_xp
    purchase_cost = Decimal(0)
    quantities: Counter[int] = Counter()
    counts: Counter[Candidate] = Counter()
    steps: list[CraftStep] = []

    def incremental_cost(recipe: Candidate) -> Decimal:
        return sum(
            (
                max(qty - max(owned.get(item.id, 0) - quantities[item.id], 0), 0) * item.unit_price
                for item, qty in recipe.ingredients
                if item.unit_price is not None
            ),
            Decimal(0),
        )

    for _ in range(MAX_PLAN_CRAFTS):
        level = level_at(xp)
        if not exact and request.target_level is not None and level >= request.target_level:
            break
        choices = [
            recipe
            for recipe in eligible
            if (steps[-1].required_level if steps else 1) <= recipe.level <= level
            and counts[recipe] < (goals[recipe] if exact else request.max_per_recipe)
            and purchase_cost + incremental_cost(recipe) <= request.budget
        ]
        if not choices:
            break
        recipe = min(
            choices,
            key=(
                (lambda option: (option.level, option.name))
                if exact
                else lambda option, current_level=level: (
                    not (option.margin is not None and option.margin > 0),
                    counts[option],
                    -estimated_xp(current_level, option.level, option.ratio),
                    incremental_cost(option),
                    option.name,
                )
            ),
        )
        craft_xp = estimated_xp(level, recipe.level, recipe.ratio) if level < 200 else 0
        purchase_cost += incremental_cost(recipe)
        xp += craft_xp
        for item, qty in recipe.ingredients:
            quantities[item.id] += qty
        counts[recipe] += 1

        if steps and steps[-1].recipe_uuid == recipe.recipe_uuid:
            previous = steps[-1]
            steps[-1] = replace(
                previous,
                quantity=previous.quantity + 1,
                level_after=level_at(xp),
                xp=previous.xp + craft_xp,
                craft_cost=None
                if previous.unit_cost is None
                else previous.unit_cost * (previous.quantity + 1),
            )
        else:
            steps.append(
                CraftStep(
                    recipe.recipe_uuid,
                    recipe.item_uuid,
                    recipe.name,
                    recipe.level,
                    1,
                    level,
                    level_at(xp),
                    craft_xp,
                    recipe.unit_cost,
                    recipe.unit_cost,
                    recipe.margin,
                    recipe.level <= request.current_level,
                    warnings[recipe],
                )
            )

    if exact and counts != Counter(goals):
        raise ValueError(
            "The exact selection exceeds the budget or needs levels the sequence cannot reach."
        )
    shopping = [
        (
            ingredient_catalog[key].name,
            quantity - owned.get(key, 0),
            ingredient_catalog[key].unit_price is None,
        )
        for key, quantity in quantities.items()
        if quantity > owned.get(key, 0)
    ]
    missing = sorted(name for name, _, needs_price in shopping if needs_price)
    return CraftPlan(
        request.profession,
        version,
        steps,
        [
            (recipe.name, flags)
            for recipe, flags in warnings.items()
            if flags and recipe not in counts and recipe.level <= level_at(xp)
        ],
        market_list(shopping),
        missing,
        sorted(
            (ingredient_catalog[key].name, qty - quantities[key])
            for key, qty in owned.items()
            if qty > quantities[key]
        ),
        purchase_cost,
        None
        if any(step.craft_cost is None for step in steps)
        else sum((step.craft_cost for step in steps), Decimal(0)),
        None if missing else request.budget - purchase_cost,
        xp - start_xp,
        level_at(xp),
        None if request.target_level is None else level_at(xp) >= request.target_level,
    )


class CraftingPlanner:
    def __init__(self, session: Session, market: str, data_directory: Path) -> None:
        self.session = session
        self.prices = PriceService(session, market)
        self.sales = SalesRepository(session)
        self.data_directory = data_directory

    def create(self, request: PlannerInput) -> CraftPlan:
        batch = self.session.scalar(
            select(ImportBatch)
            .where(ImportBatch.dataset == DATASET, ImportBatch.status == "completed")
            .order_by(ImportBatch.id.desc())
            .limit(1)
        )
        match = None if batch is None else re.fullmatch(r"dofus3-([0-9.]+)\.json", batch.filename)
        if match is None:
            raise ValueError("No pinned Dofus 3 recipe release is available.")
        version = match[1]
        path = self.data_directory / f"planner-catalog-{version}.json"
        try:
            metadata = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ValueError(f"Planner metadata for Dofus {version} is unavailable.") from error
        if metadata["version"] != version or metadata["checksum"] != batch.checksum:
            raise ValueError("Planner metadata does not match the active release.")

        recipes = _latest_recipe_catalog(self.session, professions=(request.profession.strip(),))
        if not recipes:
            raise ValueError("Choose a profession with verified recipes.")
        resource_ids, boss_ids = set(metadata["resources"]), set(metadata["boss_drops"])
        ingredient_ids = {
            key for recipe in recipes for key, _, _ in recipe.ingredients if key is not None
        }
        product_ids = {recipe.crafted_item_id for recipe in recipes}
        prices = self.prices.current_for_items(list(ingredient_ids | product_ids))
        items = {
            item.id: item
            for item in self.session.scalars(
                select(Item).where(Item.id.in_(ingredient_ids | product_ids))
            )
        }
        identifiers = {
            key: int(item.identity_category.removeprefix("dofus:")) for key, item in items.items()
        }
        ingredients = {
            key: Ingredient(
                key,
                items[key].display_name,
                prices[key].unit_price if key in prices else None,
                identifiers[key] in resource_ids,
                identifiers[key] in boss_ids,
            )
            for key in ingredient_ids
        }
        asks = defaultdict(list)
        for listing in self.sales.active_for_item_ids(product_ids):
            if listing.asking_price is not None:
                asks[listing.item_id].append(Decimal(listing.asking_price))
        sold = defaultdict(list)
        for key, price in self.sales.sold_prices(product_ids):
            sold[key].append(Decimal(price))

        def sale_value(item_id: int) -> Decimal | None:
            values = []
            if asks[item_id]:
                values.append(min(asks[item_id]))
            if sold[item_id]:
                values.append(median(sold[item_id]))
            return (
                min(values) if values else prices[item_id].unit_price if item_id in prices else None
            )

        candidates = []
        for recipe in recipes:
            level = recipe_profession_level(recipe)
            rule = metadata["recipes"].get(str(identifiers[recipe.crafted_item_id]))
            if (
                level is None
                or rule is None
                or any(key not in ingredients for key, _, _ in recipe.ingredients)
            ):
                continue
            candidates.append(
                Candidate(
                    recipe.recipe_uuid,
                    recipe.item_uuid,
                    recipe.display_name,
                    level,
                    rule["xp_ratio"],
                    tuple((ingredients[key], qty) for key, _, qty in recipe.ingredients),
                    sale_value(recipe.crafted_item_id),
                    rule["restricted"],
                )
            )
        return build_plan(request, version, candidates)

    def current(self, plan: dict) -> bool:
        identities = {UUID(step["recipe_uuid"]) for step in plan["steps"]}
        current = set(
            self.session.scalars(
                select(Recipe.uuid).where(Recipe.uuid.in_(identities), recipe_dataset_clause())
            )
        )
        return current == identities

    def save(self, plan: CraftPlan, *, commit: bool = True) -> CraftingPlan:
        record = CraftingPlan(
            profession=plan.profession, plan_json=json.dumps(asdict(plan), default=str)
        )
        self.session.add(record)
        self.session.flush()
        if commit:
            self.session.commit()
        return record

    def saved(self) -> list[CraftingPlan]:
        return list(self.session.scalars(select(CraftingPlan).order_by(CraftingPlan.id.desc())))

    def find(self, plan_uuid: UUID) -> CraftingPlan | None:
        return self.session.scalar(select(CraftingPlan).where(CraftingPlan.uuid == plan_uuid))

    def change_status(self, record: CraftingPlan, status: PlanStatus) -> None:
        record.status = status
        self.session.commit()
