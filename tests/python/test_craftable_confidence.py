from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from dofus_touch_economy.models import Item, PriceObservation, Recipe, RecipeIngredient
from dofus_touch_economy.services.craftable_confidence import craftable_confidences

NOW = datetime(2026, 12, 25, tzinfo=UTC)


@pytest.fixture
def recipe():
    item = Item(id=1, uuid=uuid4(), display_name="Example ring")
    return Recipe(
        crafted_item=item,
        crafted_item_id=item.id,
        ingredients=[
            RecipeIngredient(item_id=2, quantity=2, raw_name="Ore", normalized_name="ore"),
            RecipeIngredient(item_id=3, quantity=1, raw_name="Wax", normalized_name="wax"),
            RecipeIngredient(item_id=3, quantity=3, raw_name="Wax", normalized_name="wax"),
        ],
    )


def quote(item_id, source, price, *, age=0, contributor_id="owner", lot_quantity=1):
    return PriceObservation(
        id=item_id,
        item_id=item_id,
        source=source,
        market_context="Tal Kasha",
        observed_at=NOW - timedelta(days=age),
        recorded_at=NOW - timedelta(days=age),
        total_price=price,
        lot_quantity=lot_quantity,
        contributor_id=contributor_id,
        observed_by_contributor=False,
    )


def score(recipe, *observations, now=NOW):
    groups = {row.item_id: [row] for row in observations}
    return craftable_confidences([recipe], groups, now)[recipe.crafted_item.uuid]


def test_score_weights_each_ingredient_by_cost_and_rechecks_all_its_slots(recipe):
    result = score(
        recipe,
        quote(1, "screenshot_pack", 1000),
        quote(2, "manual", 100, lot_quantity=10),
        quote(3, "screenshot_average", 20),
    )
    # Equipment 80, ingredients (95*20 + 60*80)/100 = 67, overall 73.5.
    assert result.equipment_confidence == 80
    assert result.ingredient_confidence == 67
    assert (result.overall_confidence, result.tier, result.band) == (74, "bronze", "verify")
    assert [row.item for row in result.weakest_inputs] == ["Wax"]
    assert result.top_recheck_gain.item == "Wax"
    assert result.top_recheck_gain.points == 14


def test_missing_prices_are_capped_and_untrusted_benchmarks_do_not_fill_gaps(recipe):
    result = score(recipe, quote(1, "game_average", 1000), quote(2, "manual", 10))
    assert (result.overall_confidence, result.tier, result.band) == (40, "grey", "research")
    assert result.equipment_confidence is None
    assert result.ingredient_confidence == 95
    assert [row.item for row in result.missing_inputs] == ["Example ring", "Wax"]
    assert result.top_recheck_gain is None

    missing_equipment = score(recipe, quote(2, "manual", 10), quote(3, "manual", 20))
    assert missing_equipment.top_recheck_gain.kind == "equipment"
    assert missing_equipment.top_recheck_gain.points == 55
    assert score(recipe).overall_confidence == 0


def test_existing_source_scores_age_and_staleness_are_recomputed_on_read(recipe):
    inputs = (
        quote(1, "manual", 1000, age=13),
        quote(2, "manual", 10),
        quote(3, "manual", 20),
    )
    current = score(recipe, *inputs)
    aged = score(recipe, *inputs, now=NOW + timedelta(days=1))
    assert current.equipment_confidence == 75 and not current.stale_inputs
    assert aged.equipment_confidence == 73
    assert aged.stale_inputs[0].item == "Example ring"
    assert aged.stale_inputs[0].age_days == 14
    assert aged.overall_confidence == current.overall_confidence - 1
    assert (aged.tier, aged.band) == ("silver", "craft-ready")


def test_online_fallback_uses_research_source_score_only_for_verified_contribution(recipe):
    inputs = (quote(2, "manual", 10), quote(3, "manual", 20))
    result = score(recipe, quote(1, "online", 1000), *inputs)
    assert result.equipment_confidence == 30
    assert result.overall_confidence == 63
    assert result.weakest_inputs[0].source == "online"
    assert score(recipe, quote(1, "online", 1000, contributor_id="other"), *inputs).missing_inputs
    assert score(recipe, quote(1, "sale_completed", 1000), *inputs).tier == "gold"
