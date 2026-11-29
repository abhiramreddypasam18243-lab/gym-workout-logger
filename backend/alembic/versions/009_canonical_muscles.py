"""Rewrite saved muscle and equipment names to the canonical spellings (D-39).

The catalogue filter offered "quadriceps" while exercises were stored as "quads", so
custom exercises and weekly set targets could be saved under a name nothing else matched.
Known aliases are rewritten; names that are already canonical, or unknown, are left alone.

Revision ID: 009_canonical_muscles
Revises: 008_demo_text_cleanup
"""

from collections.abc import Sequence

from alembic import op
from app.domain.exercises import EQUIPMENT_ALIASES, MUSCLE_ALIASES

revision: str = "009_canonical_muscles"
down_revision: str | None = "008_demo_text_cleanup"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _q(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def upgrade() -> None:
    # asyncpg runs one statement per call
    op.execute("UPDATE exercises SET primary_muscle = lower(trim(primary_muscle)), equipment = lower(trim(equipment))")
    for alias, canonical in MUSCLE_ALIASES.items():
        op.execute(f"UPDATE exercises SET primary_muscle = {_q(canonical)} WHERE primary_muscle = {_q(alias)}")
    for alias, canonical in EQUIPMENT_ALIASES.items():
        op.execute(f"UPDATE exercises SET equipment = {_q(canonical)} WHERE equipment = {_q(alias)}")

    op.execute(
        "DELETE FROM muscle_set_targets a WHERE a.muscle <> lower(trim(a.muscle)) AND EXISTS "
        "(SELECT 1 FROM muscle_set_targets b WHERE b.user_id = a.user_id AND b.muscle = lower(trim(a.muscle)))"
    )
    op.execute("UPDATE muscle_set_targets SET muscle = lower(trim(muscle))")
    for alias, canonical in MUSCLE_ALIASES.items():
        # A user who set both spellings keeps the canonical target
        op.execute(
            f"DELETE FROM muscle_set_targets a WHERE a.muscle = {_q(alias)} AND EXISTS "
            f"(SELECT 1 FROM muscle_set_targets b WHERE b.user_id = a.user_id AND b.muscle = {_q(canonical)})"
        )
        op.execute(f"UPDATE muscle_set_targets SET muscle = {_q(canonical)} WHERE muscle = {_q(alias)}")


def downgrade() -> None:
    # Spelling cleanup only; the old aliases carried no extra information.
    pass
