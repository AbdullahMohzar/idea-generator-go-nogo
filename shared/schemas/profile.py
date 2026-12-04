from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class GoalType(StrEnum):
    STARTUP = "startup"
    PORTFOLIO = "portfolio"
    COURSE_PROJECT = "course_project"


class ComputeTier(StrEnum):
    LAPTOP = "laptop"
    FREE_GPU = "free_gpu"
    PAID = "paid"


class StudentProfile(BaseModel):
    user_id: str
    skills: list[str] = Field(default_factory=list)
    hours_per_week: float = Field(gt=0, le=168)
    weeks_available: int = Field(ge=1, le=260)
    team_size: int = Field(ge=1, le=50)
    compute: ComputeTier = ComputeTier.LAPTOP
    goal: GoalType = GoalType.PORTFOLIO
    interests: list[str] = Field(default_factory=list)
    profile_version: int = Field(default=1, ge=1)

    @property
    def total_available_hours(self) -> float:
        return self.hours_per_week * self.weeks_available * self.team_size


class StudentProfileUpdate(BaseModel):
    skills: list[str] | None = None
    hours_per_week: float | None = Field(default=None, gt=0, le=168)
    weeks_available: int | None = Field(default=None, ge=1, le=260)
    team_size: int | None = Field(default=None, ge=1, le=50)
    compute: ComputeTier | None = None
    goal: GoalType | None = None
    interests: list[str] | None = None
