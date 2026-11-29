"""AC-127 (D-39): one spelling per muscle group and equipment.

The catalogue filter offered "quadriceps" while exercises were stored as "quads", so the
filter found nothing and custom exercises saved under it were not lower body for the
overload hint or counted towards a "quads" weekly target.
"""

import json
import re
from pathlib import Path

import pytest

from app.domain.exercises import EQUIPMENT, MOVEMENT_PATTERNS, MUSCLE_GROUPS, normalize_muscle
from app.seed.loader import run_seed
from tests.test_acceptance_gaps import make_user, session_factory  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
EXERCISES = json.loads((ROOT / "backend/app/seed/data/exercises.json").read_text(encoding="utf-8"))


def test_ac_127_seed_and_frontend_use_the_canonical_lists():
    for ex in EXERCISES:
        assert ex["primary_muscle"] in MUSCLE_GROUPS, ex["name"]
        assert ex["equipment"] in EQUIPMENT, ex["name"]
        assert ex["movement_pattern"] in MOVEMENT_PATTERNS, ex["name"]
    # Every muscle group has exercises, and names are unique
    assert {ex["primary_muscle"] for ex in EXERCISES} == set(MUSCLE_GROUPS)
    assert len({ex["name"].lower() for ex in EXERCISES}) == len(EXERCISES)
    ts = (ROOT / "frontend/src/utils/exercises.ts").read_text(encoding="utf-8")

    def ts_list(name: str) -> tuple[str, ...]:
        body = re.search(rf"export const {name} = \[(.*?)\]", ts, re.S)
        assert body, name
        return tuple(re.findall(r"'([a-z_]+)'", body.group(1)))

    assert ts_list("MUSCLE_GROUPS") == MUSCLE_GROUPS
    assert ts_list("EQUIPMENT") == EQUIPMENT
    assert normalize_muscle(" Quadriceps ") == "quads"
    with pytest.raises(ValueError):
        normalize_muscle("wings")


@pytest.mark.asyncio
async def test_ac_127_aliases_are_saved_and_filtered_canonically(session_factory):  # noqa: F811
    async with session_factory() as db:
        await run_seed(db)
        await db.commit()
    _, client = await make_user(session_factory, "muscles@example.com")
    async with client:
        res = await client.post(
            "/api/exercises",
            json={"name": "Sissy Squat", "primary_muscle": "Quadriceps", "equipment": "Body Weight"},
        )
        assert res.status_code == 201, res.text
        assert (res.json()["primary_muscle"], res.json()["equipment"]) == ("quads", "bodyweight")

        bad = await client.post("/api/exercises", json={"name": "X", "primary_muscle": "wings", "equipment": "barbell"})
        assert bad.status_code == 422

        found = (await client.get("/api/exercises", params={"muscle": "quadriceps", "limit": 100})).json()
        names = {e["name"] for e in found}
        assert "Sissy Squat" in names and "Barbell Back Squat" in names
        assert {e["primary_muscle"] for e in found} == {"quads"}

        res = await client.put("/api/analytics/weekly-volume/targets", json={"targets": {"Quadriceps": 12, "abs": 6}})
        assert res.status_code == 200, res.text
        assert res.json()["targets"] == {"quads": 12, "core": 6}
        bad = await client.put("/api/analytics/weekly-volume/targets", json={"targets": {"wings": 3}})
        assert bad.status_code == 422


@pytest.mark.asyncio
async def test_ac_127_whole_catalogue_is_reachable_past_the_page_size(session_factory):  # noqa: F811
    async with session_factory() as db:
        await run_seed(db)
        await db.commit()
    _, client = await make_user(session_factory, "pages@example.com")
    async with client:
        first = (await client.get("/api/exercises", params={"limit": 100, "offset": 0})).json()
        second = (await client.get("/api/exercises", params={"limit": 100, "offset": 100})).json()
    assert len(first) + len(second) == len(EXERCISES)
