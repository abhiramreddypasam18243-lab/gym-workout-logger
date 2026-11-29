"""Canonical muscle groups and equipment for exercises (D-39).

Pure module — no framework, database, or clock imports (D-20). Exercises, weekly set
targets and the overload hint all compare muscle names by exact match, so every name is
normalised here: the catalogue filter once offered "quadriceps" while exercises were
stored as "quads", and the filter found nothing.
"""

MUSCLE_GROUPS: tuple[str, ...] = (
    "chest",
    "back",
    "shoulders",
    "biceps",
    "triceps",
    "forearms",
    "core",
    "quads",
    "hamstrings",
    "glutes",
    "calves",
)

EQUIPMENT: tuple[str, ...] = (
    "barbell",
    "dumbbell",
    "kettlebell",
    "cable",
    "machine",
    "smith_machine",
    "band",
    "bodyweight",
)

MOVEMENT_PATTERNS: tuple[str, ...] = (
    "horizontal_push",
    "vertical_push",
    "horizontal_pull",
    "vertical_pull",
    "squat",
    "hinge",
    "lunge",
    "carry",
    "isolation",
    "core",
)

MUSCLE_ALIASES: dict[str, str] = {
    "quadriceps": "quads",
    "quad": "quads",
    "lats": "back",
    "upper back": "back",
    "traps": "back",
    "delts": "shoulders",
    "shoulder": "shoulders",
    "abs": "core",
    "abdominals": "core",
    "obliques": "core",
    "hamstring": "hamstrings",
    "glute": "glutes",
    "calf": "calves",
    "bicep": "biceps",
    "tricep": "triceps",
    "forearm": "forearms",
}

EQUIPMENT_ALIASES: dict[str, str] = {
    "smith machine": "smith_machine",
    "smith": "smith_machine",
    "resistance band": "band",
    "bands": "band",
    "body weight": "bodyweight",
    "none": "bodyweight",
    "kettlebells": "kettlebell",
    "dumbbells": "dumbbell",
}


def normalize_muscle(value: str) -> str:
    """Canonical muscle group for `value`; raises ValueError for an unknown one."""
    key = " ".join(value.strip().lower().replace("_", " ").split())
    key = MUSCLE_ALIASES.get(key, key)
    if key not in MUSCLE_GROUPS:
        raise ValueError(f"unknown muscle group '{value}'; use one of: {', '.join(MUSCLE_GROUPS)}")
    return key


def normalize_equipment(value: str) -> str:
    """Canonical equipment for `value`; raises ValueError for an unknown one."""
    key = " ".join(value.strip().lower().split())
    key = EQUIPMENT_ALIASES.get(key, key).replace(" ", "_")
    if key not in EQUIPMENT:
        raise ValueError(f"unknown equipment '{value}'; use one of: {', '.join(EQUIPMENT)}")
    return key


def normalize_movement_pattern(value: str) -> str:
    """Canonical movement pattern, or "" when none is given; raises ValueError otherwise."""
    key = value.strip().lower().replace(" ", "_").replace("-", "_")
    if key and key not in MOVEMENT_PATTERNS:
        raise ValueError(f"unknown movement pattern '{value}'; use one of: {', '.join(MOVEMENT_PATTERNS)}")
    return key
