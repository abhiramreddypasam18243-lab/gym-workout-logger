"""Drop the spec reference from the synthetic demo account's stored text.

The demo seed wrote " (AC-106)" into the profile name, goal rationale and every session and
intake note, so the reference showed on screen (dashboard greeting, history). New demo
accounts are seeded without it; this removes it from accounts already seeded. Only the
exact suffix the seed wrote is touched, on the demo account's own rows.

Revision ID: 008_demo_text_cleanup
Revises: 007_planner_data_fixes
"""

from collections.abc import Sequence

from alembic import op

revision: str = "008_demo_text_cleanup"
down_revision: str | None = "007_planner_data_fixes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEMO_USER = "(SELECT id FROM users WHERE email = 'demo@titanstrength.test')"
SUFFIX = " (AC-106)"

# (table, column) pairs the demo seed filled; each table has a user_id column
COLUMNS = [
    ("user_profiles", "display_name"),
    ("nutrition_goals", "rationale"),
    ("workout_sessions", "notes"),
    ("nutrition_logs", "notes"),
]


def upgrade() -> None:
    for table, column in COLUMNS:
        # asyncpg runs one statement per call
        op.execute(
            f"UPDATE {table} SET {column} = replace({column}, '{SUFFIX}', '') "
            f"WHERE user_id = {DEMO_USER} AND {column} LIKE '%{SUFFIX}'"
        )


def downgrade() -> None:
    # Text-only cleanup; nothing to restore.
    pass
