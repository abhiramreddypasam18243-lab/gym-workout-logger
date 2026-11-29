"""Schemas for weekly set targets per muscle group (D-34, AC-125)."""

from typing import Annotated

from pydantic import Field, field_validator

from app.domain.exercises import normalize_muscle
from app.schemas.base import StrictSchema


class MuscleSetTargetsUpdate(StrictSchema):
    # muscle group -> working sets per week; an empty object clears every target
    targets: dict[Annotated[str, Field(min_length=1, max_length=50)], Annotated[int, Field(ge=1, le=40)]] = Field(
        ..., max_length=20
    )

    @field_validator("targets")
    @classmethod
    def _canonical_muscles(cls, v: dict[str, int]) -> dict[str, int]:
        # "Quadriceps" and "quads" are one target (D-39); unknown muscles are refused
        out: dict[str, int] = {}
        for muscle, sets in v.items():
            out[normalize_muscle(muscle)] = sets
        return out
