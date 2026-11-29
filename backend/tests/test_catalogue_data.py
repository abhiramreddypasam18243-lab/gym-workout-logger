"""AC-129 (D-43): catalogue data rules for the enlarged food and recipe seed."""

import json
import re
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.nutrition import Food, Recipe
from app.seed.loader import run_seed
from tests.test_acceptance_gaps import session_factory  # noqa: F401

DATA = Path(__file__).resolve().parent.parent / "app" / "seed" / "data"
FOODS = json.loads((DATA / "foods.json").read_text(encoding="utf-8"))
RECIPES = json.loads((DATA / "recipes.json").read_text(encoding="utf-8"))
BY_NAME = {f["name"]: f for f in FOODS}


def _totals(recipe: dict) -> tuple[float, float]:
    kcal = prot = 0.0
    for ing in recipe["ingredients"]:
        food = BY_NAME.get(ing.get("food_name") or "")
        if food:
            kcal += float(food["nutrients"]["energy_kcal"]) * ing["edible_weight_g"] / 100
            prot += float(food["nutrients"]["protein_g"]) * ing["edible_weight_g"] / 100
    return kcal, prot


def test_ac_129_usda_foods_cite_an_fdc_id_and_full_macros():
    usda = [f for f in FOODS if f["data_source"].startswith("USDA")]
    assert len(usda) >= 80
    for f in usda:
        assert re.search(r"FDC: \d+", f["source_reference"] or ""), f["name"]
        assert {"energy_kcal", "protein_g", "carbs_g", "fat_g"} <= set(f["nutrients"]), f["name"]
    # The cooked-for-raw error found in review stays fixed (SR Legacy 171077: 120 kcal, 22.5 g protein)
    chicken = BY_NAME["Chicken Breast (Raw)"]
    assert (chicken["nutrients"]["energy_kcal"], chicken["nutrients"]["protein_g"]) == (120.0, 22.5)


def test_ac_129_recipe_tags_follow_their_rules():
    for r in RECIPES:
        kcal, prot = _totals(r)
        high = kcal > 0 and 4 * prot / kcal >= 0.20
        assert ("high_protein" in r["diet_tags"]) == high, (r["name"], round(4 * prot / kcal * 100, 1))
        cheap = r["cost_minor_per_serving"] <= 5000
        assert ("budget_friendly" in r["diet_tags"]) == cheap, r["name"]


@pytest.mark.parametrize(
    ("category_or_word", "allergen"),
    [("fish_seafood:fish", "fish"), ("Cashews", "tree_nuts"), ("Sesame", "sesame"), ("Edamame", "soy"), ("Tofu", "soy")],
)
def test_ac_129_allergens_match_the_food(category_or_word, allergen):
    if category_or_word.startswith("fish_seafood:"):
        foods = [f for f in FOODS if f["food_category"] == "fish_seafood" and "Shrimp" not in f["name"]]
    else:
        foods = [f for f in FOODS if category_or_word in f["name"]]
    assert foods
    for f in foods:
        assert allergen in f["allergens"], f["name"]


@pytest.mark.asyncio
async def test_ac_129_new_catalogue_is_seeded_and_linked(session_factory):  # noqa: F811
    async with session_factory() as db:
        counts = await run_seed(db)
        await db.commit()
    assert counts["foods_inserted"] == len(FOODS)
    assert counts["recipes_inserted"] == len(RECIPES)
    async with session_factory() as db:
        recipes = (await db.execute(select(Recipe).options(selectinload(Recipe.ingredients)))).scalars().all()
        foods = (await db.execute(select(Food))).scalars().all()
    assert len(foods) == len(FOODS) and len(recipes) == len(RECIPES)
    for r in recipes:
        assert all(i.food_id is not None or "unverified" in i.ingredient_name.lower() for i in r.ingredients), r.name
