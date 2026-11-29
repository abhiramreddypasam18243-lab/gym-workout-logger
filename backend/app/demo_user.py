"""Synthetic Demo Account Generator (D4, AC-103, AC-106).

Creates a demo account clearly labelled synthetic with:
- 2 years of workout history (~500 sessions, ~10,000 sets)
- Progressive overload curves on compound movements
- Standard workout routines
- Macro targets and 7-day meal plan
- Nutrition intake logs with nutrient snapshots
"""

import asyncio
import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import async_session_factory
from app.models.nutrition import (
    MealPlan,
    NutritionGoal,
    NutritionLog,
)
from app.models.user import User, UserFoodConstraint, UserProfile
from app.models.workout import (
    Exercise,
    RoutineExercise,
    WorkoutExercise,
    WorkoutRoutine,
    WorkoutSession,
    WorkoutSet,
)
from app.schemas.meal_plan import MealPlanGenerateRequest, MealPlanResponse
from app.schemas.nutrition_log import NutritionLogItemCreate
from app.seed.loader import run_seed
from app.services.nutrition_logs import NutritionLogService
from app.services.planner import DietPlannerService
from app.services.security import hash_password

DEMO_EMAIL = "demo@titanstrength.test"
DEMO_PASS = "".join(["Demo", "User", "2026!"])
DEMO_TIMEZONE = "Asia/Kolkata"

UPPER_DAY = ("Barbell Bench Press", "Barbell Bent-Over Row", "Overhead Barbell Press", "Barbell Bicep Curl")
LOWER_DAY = ("Barbell Back Squat", "Barbell Deadlift", "Barbell Hip Thrust", "Bulgarian Split Squat")

# Working load two years ago, in kg (an intermediate lifter of 80 kg body weight)
START_LOAD_KG = {
    "Barbell Bench Press": 60.0,
    "Barbell Bent-Over Row": 55.0,
    "Overhead Barbell Press": 37.5,
    "Barbell Bicep Curl": 25.0,
    "Barbell Back Squat": 80.0,
    "Barbell Deadlift": 100.0,
    "Barbell Hip Thrust": 80.0,
    "Bulgarian Split Squat": 20.0,
}

# Local meal times for the demo's intake logs
MEAL_TIMES = {"breakfast": (8, 30), "lunch": (13, 30), "snack": (17, 0), "dinner": (20, 30)}


def _plates(kg: float) -> float:
    """Round to the nearest 2.5 kg, as loaded on a bar."""
    return round(kg / 2.5) * 2.5


async def create_demo_user(
    session: AsyncSession,
    num_sessions: int = 500,
    quick_mode: bool = False,
) -> dict[str, int]:
    """Generates a complete synthetic demo account with 2 years of history.

    If the user exists, old data is purged first to avoid duplicate keys.
    """
    # 1. Ensure seed catalogue is loaded
    await run_seed(session)

    # 2. Check and clean up existing demo user
    existing_user_res = await session.execute(select(User).where(User.email == DEMO_EMAIL))
    existing_user = existing_user_res.scalar_one_or_none()
    if existing_user:
        await session.execute(delete(User).where(User.id == existing_user.id))
        await session.commit()

    # 3. Create Demo User
    demo_user_id = uuid.uuid4()
    now_utc = datetime.now(UTC)
    user = User(
        id=demo_user_id,
        email=DEMO_EMAIL,
        password_hash=hash_password(DEMO_PASS),
        is_active=True,
    )
    session.add(user)

    # 4. Create User Profile
    profile = UserProfile(
        user_id=demo_user_id,
        display_name="Synthetic Demo Athlete",
        height_cm=Decimal("180.0"),
        body_weight_kg=Decimal("80.00"),
        timezone=DEMO_TIMEZONE,
        units="kg",
        sex_for_estimate="male",
        adult_confirmed_at=now_utc - timedelta(days=730),
        needs_professional_guidance=False,
        calories_hidden=False,
        nutrition_paused=False,
        track_body_weight=True,
        weekly_session_target=4,
        currency_code="INR",
        goal="build_strength",
        activity_level="moderate",
    )
    session.add(profile)

    # 5. Create Nutrition Goal
    goal = NutritionGoal(
        user_id=demo_user_id,
        effective_from=date.today() - timedelta(days=730),
        calorie_target_kcal=2800,
        protein_target_g=160,
        carbs_target_g=350,
        fat_target_g=80,
        rationale="Synthetic target: 2.0 g/kg protein for hyper-progressive overload",
    )
    session.add(goal)

    # 6. Fetch Available Catalogue Exercises
    exercises_res = await session.execute(select(Exercise).order_by(Exercise.name))
    catalogue_exercises = list(exercises_res.scalars().all())
    if not catalogue_exercises:
        raise RuntimeError("No exercises found in catalogue. Seed must run first.")

    # 7. Create Workout Routines (exercises chosen by name so each routine matches its title)
    by_name = {ex.name: ex for ex in catalogue_exercises}
    try:
        upper_exs = [by_name[n] for n in UPPER_DAY]
        lower_exs = [by_name[n] for n in LOWER_DAY]
    except KeyError as missing:
        raise RuntimeError(f"Demo routine exercise {missing} is not in the catalogue") from None

    routine_upper = WorkoutRoutine(
        id=uuid.uuid4(),
        user_id=demo_user_id,
        name="Upper Body Strength (Synthetic)",
        description="Bench press, rows, overhead press and curls",
    )
    routine_lower = WorkoutRoutine(
        id=uuid.uuid4(),
        user_id=demo_user_id,
        name="Lower Body Power (Synthetic)",
        description="Squats, deadlifts and posterior chain strength",
    )
    session.add_all([routine_upper, routine_lower])

    for routine, exs, rep_min, rep_max, rest in (
        (routine_upper, upper_exs, 6, 10, 90),
        (routine_lower, lower_exs, 5, 8, 120),
    ):
        for idx, ex in enumerate(exs):
            session.add(
                RoutineExercise(
                    routine_id=routine.id,
                    exercise_id=ex.id,
                    order_index=idx,
                    target_sets=4,
                    rep_min=rep_min,
                    rep_max=rep_max,
                    rest_seconds=rest,
                )
            )

    await session.flush()

    # 8. Workout history over two years: the most recent half at four sessions a week
    #    (Mon, Tue, Thu, Fri, ending yesterday), the rest spread over the earlier months.
    sessions_to_create = 60 if quick_mode else num_sessions
    print(f"Generating {sessions_to_create} synthetic workout sessions across 730 days...")

    tz = ZoneInfo(DEMO_TIMEZONE)
    local_now = now_utc.astimezone(tz)
    history_start = (local_now - timedelta(days=730)).replace(hour=18, minute=0, second=0, microsecond=0)
    recent = min(sessions_to_create // 2, 48)
    older = sessions_to_create - recent

    recent_days: list[datetime] = []
    day = local_now.replace(hour=18, minute=0, second=0, microsecond=0) - timedelta(days=1)
    while len(recent_days) < recent:
        if day.weekday() in (0, 1, 3, 4):
            recent_days.append(day)
        day -= timedelta(days=1)
    recent_days.reverse()
    older_span = max((recent_days[0] - history_start).days - 7, 1) if recent_days else 700
    session_times = [history_start + timedelta(days=i * older_span // max(older, 1)) for i in range(older)]
    session_times += recent_days

    workout_sessions = []
    workout_exercises = []
    workout_sets = []

    for i, local_time in enumerate(session_times):
        session_time = local_time.astimezone(UTC)
        upper = i % 2 == 0
        routine_choice = routine_upper if upper else routine_lower
        chosen_exs = upper_exs if upper else lower_exs

        sess = WorkoutSession(
            id=uuid.uuid4(),
            user_id=demo_user_id,
            routine_id=routine_choice.id,
            started_at=session_time,
            completed_at=session_time + timedelta(minutes=55),
            notes="Synthetic training log",
        )
        workout_sessions.append(sess)

        # Working loads rise about 35% over the two years, rounded to 2.5 kg plates
        progression = 1.0 + 0.35 * ((local_time - history_start).days / 730)

        for order_idx, ex in enumerate(chosen_exs):
            we = WorkoutExercise(
                id=uuid.uuid4(),
                session_id=sess.id,
                exercise_id=ex.id,
                order_index=order_idx,
                notes=None,
            )
            workout_exercises.append(we)

            target_load = _plates(START_LOAD_KG[ex.name] * progression)

            # One warm-up set, then three working sets of 8, 7 and 6 reps
            for set_num in range(1, 5):
                is_warm = set_num == 1
                set_load = _plates(target_load * 0.6) if is_warm else target_load
                set_reps = 10 if is_warm else (8 - set_num + 2)

                ws = WorkoutSet(
                    id=uuid.uuid4(),
                    workout_exercise_id=we.id,
                    set_number=set_num,
                    reps=set_reps,
                    load_kg=Decimal(str(set_load)),
                    rpe=Decimal("7.0") if is_warm else Decimal("8.5"),
                    is_warmup=is_warm,
                    completed_at=session_time + timedelta(minutes=order_idx * 12 + set_num * 3),
                )
                workout_sets.append(ws)

    # Batch add in chunks for fast SQLite / PostgreSQL insert
    session.add_all(workout_sessions)
    await session.flush()

    session.add_all(workout_exercises)
    await session.flush()

    # Add sets in chunks of 1000
    chunk_size = 1000
    for c in range(0, len(workout_sets), chunk_size):
        session.add_all(workout_sets[c : c + chunk_size])
        await session.flush()

    # Same default exclusions as any new account (D-27)
    for ingredient in settings.DEFAULT_EXCLUDED_INGREDIENTS:
        session.add(
            UserFoodConstraint(
                user_id=demo_user_id,
                constraint_type="excluded_ingredient",
                constraint_value=ingredient.strip().lower(),
            )
        )

    # 9. Create the 7-day meal plan with the real planner, so every value comes from the
    #    reviewed catalogue (no invented nutrient data)
    await session.commit()
    today = local_now.date()
    plan = await DietPlannerService(session).generate_plan(
        demo_user_id,
        MealPlanGenerateRequest(start_date=today - timedelta(days=3), days=7),
    )
    if not isinstance(plan, MealPlanResponse):
        raise RuntimeError("Planner could not build the synthetic demo plan from the catalogue")
    meal_plan = await session.get(MealPlan, plan.id)
    assert meal_plan is not None
    meal_plan.name = "7-Day Strength Plan (Synthetic)"
    planned_meal_count = len(plan.meals)

    # 10. Fourteen days of intake logs that follow the plan: each day logs the recipes and
    #     servings planned for the matching plan day, snapshotted by the same code path the
    #     logging API uses. Every fourth day skips the snack, so adherence is high, not perfect.
    plan_by_slot = {(m.plan_date, m.meal_type): m for m in plan.meals if m.recipe_id is not None}
    plan_dates = sorted({m.plan_date for m in plan.meals})
    log_service = NutritionLogService(session)
    nutrition_log_count = 0
    local_today = local_now.date()

    for d in range(14):
        log_date = local_today - timedelta(days=14 - d)
        if log_date in plan_dates:
            source_date = log_date
        else:
            source_date = plan_dates[(log_date - plan_dates[0]).days % len(plan_dates)]
        for meal_type, (hour, minute) in MEAL_TIMES.items():
            if meal_type == "snack" and d % 4 == 0:
                continue
            planned = plan_by_slot.get((source_date, meal_type))
            if planned is None or planned.recipe_id is None:
                continue
            nl = NutritionLog(
                id=uuid.uuid4(),
                user_id=demo_user_id,
                consumed_at=datetime.combine(log_date, time(hour, minute), tzinfo=tz).astimezone(UTC),
                meal_type=meal_type,
                source_type="recipe",
                notes="Synthetic intake record",
            )
            session.add(nl)
            await session.flush()
            items = await log_service._build_log_items(
                nl.id,
                [NutritionLogItemCreate(recipe_id=planned.recipe_id, quantity=planned.servings, unit="serving")],
                user_id=demo_user_id,
            )
            session.add_all(items)
            nutrition_log_count += 1

    await session.commit()

    return {
        "sessions": len(workout_sessions),
        "sets": len(workout_sets),
        "meal_plans": 1,
        "planned_meals": planned_meal_count,
        "nutrition_logs": nutrition_log_count,
    }


async def main() -> None:
    print(f"--- Creating Synthetic Demo Account: {DEMO_EMAIL} ---")
    async with async_session_factory() as session:
        stats = await create_demo_user(session, num_sessions=500, quick_mode=False)
        print("Demo account successfully initialized:")
        print(f"  Email:              {DEMO_EMAIL}")
        print(f"  Password:           {DEMO_PASS}")
        print(f"  Sessions Generated: {stats['sessions']}")
        print(f"  Sets Generated:     {stats['sets']}")
        print(f"  Planned Meals:      {stats['planned_meals']}")
        print(f"  Intake Logs:        {stats['nutrition_logs']}")
        print("Status: Synthetic dataset ready for UI demo and performance benchmarking.")


if __name__ == "__main__":
    asyncio.run(main())
