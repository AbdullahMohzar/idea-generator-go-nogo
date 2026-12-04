from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class DimensionName(StrEnum):
    DEMAND_PAIN = "demand_pain"
    COMPETITION = "competition"
    DIFFERENTIATION = "differentiation"
    FEASIBILITY = "feasibility"
    RISK = "risk"
    LEARNING = "learning"


FIRST_FIVE_DIMENSIONS: tuple[DimensionName, ...] = (
    DimensionName.DEMAND_PAIN,
    DimensionName.COMPETITION,
    DimensionName.DIFFERENTIATION,
    DimensionName.FEASIBILITY,
    DimensionName.RISK,
)

ALL_DIMENSIONS: tuple[DimensionName, ...] = (
    DimensionName.DEMAND_PAIN,
    DimensionName.COMPETITION,
    DimensionName.DIFFERENTIATION,
    DimensionName.FEASIBILITY,
    DimensionName.RISK,
    DimensionName.LEARNING,
)


class EvidenceItem(BaseModel):
    evidence_id: str  # e.g. card_8f21#c2
    card_id: str
    quote: str
    source: str
    url: str
    retrieved_at: datetime | None = None
    score: float | None = None


class DimensionScore(BaseModel):
    dimension: DimensionName
    score: float = Field(ge=0.0, le=5.0)
    confidence: float = Field(ge=0.0, le=1.0)
    evidence_ids: list[str] = Field(default_factory=list)
    features: dict[str, float | int | str | bool] = Field(default_factory=dict)
    reason: str
    rubric_version: str
    model: str


class ScoreRequest(BaseModel):
    idea_title: str
    idea_text: str
    dimension: DimensionName
    rubric_version: str
    evidence: list[EvidenceItem] = Field(default_factory=list)
    features: dict[str, float | int | str | bool] = Field(default_factory=dict)


class RubricExample(BaseModel):
    level: int = Field(ge=0, le=5)
    input: str
    expected_score: float = Field(ge=0.0, le=5.0)
    expected_evidence_ids: list[str] = Field(default_factory=list)
    rationale: str = ""


class RubricDefinition(BaseModel):
    dimension: DimensionName
    version: int = Field(ge=1)
    scale: str = "0-5"
    anchors: dict[int, str]
    features: list[str]
    output_schema: list[str]
    examples: list[RubricExample] = Field(min_length=6)

    @field_validator("anchors")
    @classmethod
    def check_all_anchors_present(cls, value: dict[int, str]) -> dict[int, str]:
        expected = {0, 1, 2, 3, 4, 5}
        if set(value.keys()) != expected:
            missing = sorted(expected - set(value.keys()))
            raise ValueError(f"Rubric must define anchors for levels 0-5; missing: {missing}")
        return value
