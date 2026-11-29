"""AC-128 (D-40): fixes from the full review of workouts and routines.

- The screens sent `order_in_session`, `order_in_routine` and set `notes`, which the strict
  schemas reject, so saving a workout or creating a routine from the app always failed (422).
- Routines and workouts could reference another user's custom exercise or routine, and an
  unknown exercise id failed as a database error instead of 404.
"""

import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.schemas.workout import (
    RoutineExerciseCreate,
    WorkoutExerciseCreate,
    WorkoutSessionCreateRequest,
    WorkoutSetCreate,
)
from app.seed.loader import run_seed
from tests.test_acceptance_gaps import make_user, session_factory  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
TYPES = (ROOT / "frontend/src/types/index.ts").read_text(encoding="utf-8")
CLIENT = (ROOT / "frontend/src/api/client.ts").read_text(encoding="utf-8")


def _ts_fields(source: str, start: str) -> set[str]:
    """Top-level field names of the TypeScript object type that begins at `start`."""
    body = source[source.index("{", source.index(start)) + 1 :]
    depth, fields, line = 0, set(), ""
    for ch in body:
        if ch == "{":
            depth += 1
        elif ch == "}":
            if depth == 0:
                break
            depth -= 1
        elif ch == "\n":
            m = re.match(r"\s*([a-z_]+)\??:", line)
            if m and depth == 0:
                fields.add(m.group(1))
            line = ""
            continue
        line += ch
    return fields


@pytest.mark.parametrize(
    ("source", "start", "model"),
    [
        (TYPES, "export interface WorkoutSessionCreate", WorkoutSessionCreateRequest),
        (TYPES, "export interface WorkoutExerciseInput", WorkoutExerciseCreate),
        (TYPES, "export interface WorkoutSetInput", WorkoutSetCreate),
        (CLIENT, "    exercises: {\n      exercise_id: string", RoutineExerciseCreate),
    ],
)
def test_ac_128_frontend_request_types_only_use_fields_the_api_accepts(source, start, model):
    sent = _ts_fields(source, start)
    accepted = set(model.model_fields)
    assert sent, start
    assert sent <= accepted, f"{start}: the API rejects {sorted(sent - accepted)}"


@pytest.mark.asyncio
async def test_ac_128_app_payloads_save_workouts_and_routines(session_factory):  # noqa: F811
    async with session_factory() as db:
        await run_seed(db)
        await db.commit()
    _, client = await make_user(session_factory, "payloads@example.com")
    now = datetime.now(UTC).isoformat()
    async with client:
        exs = (await client.get("/api/exercises", params={"q": "bench press", "limit": 100})).json()
        bench = next(e for e in exs if e["name"] == "Barbell Bench Press")
        routine = await client.post(
            "/api/routines",
            json={
                "name": "Push",
                "exercises": [{"exercise_id": bench["id"], "order_index": 0, "target_sets": 3, "rep_min": 6, "rep_max": 10}],
            },
        )
        assert routine.status_code == 201, routine.text
        workout = await client.post(
            "/api/workouts",
            json={
                "routine_id": routine.json()["id"],
                "started_at": now,
                "completed_at": now,
                "notes": None,
                "exercises": [
                    {
                        "exercise_id": bench["id"],
                        "order_index": 0,
                        "notes": None,
                        "sets": [{"set_number": 1, "reps": 8, "load_kg": 60, "is_warmup": False, "completed_at": now}],
                    }
                ],
            },
        )
        assert workout.status_code == 201, workout.text


@pytest.mark.asyncio
async def test_ac_128_foreign_custom_exercises_and_routines_are_not_found(session_factory):  # noqa: F811
    async with session_factory() as db:
        await run_seed(db)
        await db.commit()
    _, owner = await make_user(session_factory, "owner@example.com")
    _, other = await make_user(session_factory, "other@example.com")
    now = datetime.now(UTC).isoformat()
    async with owner:
        secret = (
            await owner.post(
                "/api/exercises", json={"name": "Secret Lift", "primary_muscle": "back", "equipment": "barbell"}
            )
        ).json()
        mine = (await owner.post("/api/routines", json={"name": "Mine", "exercises": []})).json()

    def workout(exercise_id: str, routine_id: str | None = None) -> dict:
        return {
            "routine_id": routine_id,
            "started_at": now,
            "completed_at": now,
            "exercises": [
                {"exercise_id": exercise_id, "sets": [{"set_number": 1, "reps": 5, "load_kg": 50, "completed_at": now}]}
            ],
        }

    async with other:
        exs = (await other.get("/api/exercises", params={"q": "deadlift", "limit": 100})).json()
        deadlift = next(e for e in exs if e["name"] == "Barbell Deadlift")["id"]
        bad_routine = await other.post(
            "/api/routines", json={"name": "Copy", "exercises": [{"exercise_id": secret["id"]}]}
        )
        assert bad_routine.status_code == 404
        assert (await other.post("/api/workouts", json=workout(secret["id"]))).status_code == 404

        saved = await other.post("/api/workouts", json=workout(deadlift))
        assert saved.status_code == 201
        wid = saved.json()["id"]
        patched = await other.patch(f"/api/workouts/{wid}", json=workout(deadlift, mine["id"]))
        assert patched.status_code == 404 and patched.json()["detail"] == "routine_not_found"
        unknown = await other.patch(f"/api/workouts/{wid}", json=workout(str(uuid.uuid4())))
        assert unknown.status_code == 404

        own = (await other.post("/api/routines", json={"name": "Own", "exercises": []})).json()
        edit = await other.patch(
            f"/api/routines/{own['id']}", json={"name": "Own", "exercises": [{"exercise_id": secret["id"]}]}
        )
        assert edit.status_code == 404
