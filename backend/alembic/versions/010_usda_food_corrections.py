"""Bring catalogue food nutrients and recipe diet tags in line with the seed files (D-43).

An audit against the official USDA SR Legacy export found 20 catalogue foods whose values or
FDC ids were wrong (for example "Chicken Breast (Raw)" carried cooked-chicken values, and
"Greek Yogurt" cited a milkshake). foods.json now holds the official values; this copies them
into databases seeded earlier. Catalogue foods are read-only to users (D-32), so the seed file
is their only source. Logged meals keep their own nutrient snapshots and are not touched.

Revision ID: 010_usda_food_corrections
Revises: 009_canonical_muscles
"""

import json
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import sqlalchemy as sa

from alembic import op

revision: str = "010_usda_food_corrections"
down_revision: str | None = "009_canonical_muscles"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Old name -> new name (the protein bar cited an id that is not in SR Legacy)
RENAMED = {"Traditional Protein Bar (Estimated)": "Protein Bar (South Beach)"}


def upgrade() -> None:
    foods_path = Path(__file__).resolve().parents[2] / "app" / "seed" / "data" / "foods.json"
    foods = json.loads(foods_path.read_text(encoding="utf-8"))

    # asyncpg runs one statement per call
    for old, new in RENAMED.items():
        op.execute(
            sa.text(
                "UPDATE foods SET name = :new WHERE lower(name) = lower(:old) AND owner_user_id IS NULL"
                " AND NOT EXISTS (SELECT 1 FROM foods f2 WHERE lower(f2.name) = lower(:new) AND f2.owner_user_id IS NULL)"
            ).bindparams(old=old, new=new)
        )

    for food in foods:
        verified = date.fromisoformat(food["verified_at"]) if food.get("verified_at") else None
        op.execute(
            sa.text(
                "UPDATE foods SET data_source = :src, source_reference = :ref, verified_at = :verified,"
                " approximate = :approx, serving_description = :serving, default_serving_g = :grams"
                " WHERE lower(name) = lower(:name) AND owner_user_id IS NULL"
            ).bindparams(
                src=food["data_source"],
                ref=food.get("source_reference"),
                verified=verified,
                approx=food.get("approximate", False),
                serving=food["serving_description"],
                grams=food.get("default_serving_g"),
                name=food["name"],
            )
        )
        for code, amount in food.get("nutrients", {}).items():
            op.execute(
                sa.text(
                    "INSERT INTO food_nutrients (food_id, nutrient_code, amount_per_100g, unit)"
                    " SELECT id, :code, :amount, :unit FROM foods"
                    " WHERE lower(name) = lower(:name) AND owner_user_id IS NULL"
                    " ON CONFLICT (food_id, nutrient_code) DO UPDATE SET amount_per_100g = EXCLUDED.amount_per_100g"
                ).bindparams(code=code, amount=amount, unit="kcal" if "kcal" in code else "g", name=food["name"])
            )

    # Recipe diet tags follow the seed file too: high_protein now means protein supplies at
    # least 20% of the recipe's energy (EU Regulation 1924/2006), checked by the seed tests
    recipes_path = foods_path.parent / "recipes.json"
    for recipe in json.loads(recipes_path.read_text(encoding="utf-8")):
        op.execute(
            sa.text(
                "DELETE FROM recipe_diet_tags WHERE recipe_id IN"
                " (SELECT id FROM recipes WHERE name = :name AND owner_user_id IS NULL)"
            ).bindparams(name=recipe["name"])
        )
        for tag in recipe.get("diet_tags", []):
            op.execute(
                sa.text(
                    "INSERT INTO recipe_diet_tags (recipe_id, diet_tag)"
                    " SELECT id, :tag FROM recipes WHERE name = :name AND owner_user_id IS NULL"
                ).bindparams(tag=tag, name=recipe["name"])
            )


def downgrade() -> None:
    # Data correction only; the earlier values were wrong.
    pass
