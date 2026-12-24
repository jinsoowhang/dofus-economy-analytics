from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import select

from dofus_touch_economy.dofus_sync import load_dofus_release
from dofus_touch_economy.models import CraftingPlan
from dofus_touch_economy.services.crafting_planner import (
    Candidate,
    CraftingPlanner,
    Ingredient,
    PlannerInput,
    build_plan,
)


def candidate(name, level, ingredients, *, value=500, ratio=100):
    return Candidate(uuid4(), uuid4(), name, level, ratio, tuple(ingredients), Decimal(value))


def test_planner_inserts_bridges_without_claiming_projected_unlocks_are_available():
    ore = Ingredient(1, "Synthetic Ore", Decimal(100), True, False)
    recipes = [
        candidate("Bridge", 70, [(ore, 1)]),
        candidate("Orino Boots", 72, [(ore, 1)]),
        candidate("Second bridge", 74, [(ore, 1)]),
        candidate("Terrdala Geta", 76, [(ore, 1)]),
    ]
    request = PlannerInput(profession="Shoemaker", current_level=70, budget=10000)
    plan = build_plan(request, "test", recipes)
    steps = {step.name: step for step in plan.steps}
    assert steps["Bridge"].level_before == 70
    assert steps["Bridge"].level_after >= 72
    assert steps["Orino Boots"].level_before >= 72
    assert not steps["Orino Boots"].available_now
    assert steps["Terrdala Geta"].level_before >= 76
    assert not steps["Terrdala Geta"].available_now
    assert all(step.quantity <= 3 for step in plan.steps)
    assert sum(step.quantity for step in plan.steps) * 100 == plan.known_ingredient_cost
    assert plan.budget_remaining == request.budget - plan.known_ingredient_cost


def test_automatic_exclusions_and_exact_missing_price_subtotal():
    ore = Ingredient(1, "Synthetic Ore", Decimal(100), True, False)
    unknown = Ingredient(2, "Synthetic Fiber", None, True, False)
    other = Ingredient(3, "Synthetic Gear", Decimal(1), False, False)
    recipes = [
        candidate("Unknown", 1, [(unknown, 1)]),
        candidate("Below cost", 1, [(ore, 1)], value=99),
        candidate("Outside", 1, [(other, 1)]),
        candidate("Usable", 1, [(ore, 2), (unknown, 1)]),
    ]
    request = PlannerInput(profession="Shoemaker", current_level=1, budget=1000)
    automatic = build_plan(request, "test", recipes)
    assert not automatic.steps
    assert "Below cost" in dict(automatic.warnings)["Below cost"]

    exact = build_plan(
        request.model_copy(update={"include": "Usable - 2", "owned": "Synthetic Ore - 3"}),
        "test",
        recipes,
    )
    assert exact.known_ingredient_cost == 100
    assert exact.total_ingredient_cost is None and exact.budget_remaining is None
    assert exact.missing_prices == ["Synthetic Fiber"]
    assert exact.shopping_list == '"Synthetic" Fiber\n×2 -\n"Synthetic" Ore\n×1'
    assert exact.leftover == []


def test_shopping_list_for_pinned_koalak_and_pippin_recipes():
    directory = Path("data/raw/dofus_pc/3.8.4.9")
    if not directory.is_dir():
        pytest.skip("Pinned client assets are stored outside Git")
    release = load_dofus_release(directory)
    rows = {row["resultId"]: row for row in release.recipes}
    candidates = []
    for item_id in (8008, 9159):
        row = rows[item_id]
        ingredients = [
            (Ingredient(key, release.items[key]["name"]["en"], Decimal(1), True, False), qty)
            for key, qty in zip(
                row["ingredientIds"]["Array"], row["quantities"]["Array"], strict=True
            )
        ]
        candidates.append(
            candidate(release.items[item_id]["name"]["en"], row["resultLevel"], ingredients)
        )
    request = PlannerInput(
        profession="Shoemaker",
        current_level=70,
        budget=1000,
        include="Koalak Belt - 5\nPippin Bloopts - 5",
    )
    plan = build_plan(request, release.version, candidates)
    assert plan.shopping_list == "\n".join(
        (
            'Dead "Blop"',
            "×15",
            'Piece of Pippin "Blop"',
            "×30",
            "Fisheralak Bone",
            "×10",
            "Kaliptus Flower",
            "×15",
            "Kwakwa Feather",
            "×10",
            "Leather Drive Belt",
            "×5",
            "Robo Mace's Chain",
            "×35",
            "Timber Substrate",
            "×10",
        )
    )
    assert [row.name for row in plan.steps] == ["Pippin Bloopts", "Koalak Belt"]
    assert plan.known_ingredient_cost == 130


def test_saved_plan_and_status_are_private(session_factory, tmp_path):
    request = PlannerInput(profession="Shoemaker", current_level=2, budget=20)
    ore = Ingredient(1, "Synthetic Ore", Decimal(1), True, False)
    plan = build_plan(request, "test", [candidate("Synthetic Boot", 2, [(ore, 1)])])
    with session_factory() as session:
        planner = CraftingPlanner(session, "Tal Kasha", tmp_path)
        record = planner.save(plan)
        plan_uuid = record.uuid
        planner.change_status(record, "crafted")
        assert planner.find(plan_uuid).status == "crafted"
    with session_factory(info={"owner_id": "another-account", "is_admin": False}) as session:
        assert session.scalar(select(CraftingPlan).where(CraftingPlan.uuid == plan_uuid)) is None
