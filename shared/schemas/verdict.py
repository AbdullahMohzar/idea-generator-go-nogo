from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, model_validator

from shared.schemas.profile import GoalType, StudentProfile
from shared.schemas.scoring import ALL_DIMENSIONS, DimensionName, DimensionScore


class VerdictLabel(StrEnum):
    GO = "GO"
    PIVOT = "PIVOT"
    NO_GO = "NO-GO"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class StabilityLabel(StrEnum):
    STABLE = "STABLE"
    BORDERLINE = "BORDERLINE"


class GateStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"


class GateDetail(BaseModel):
    status: GateStatus
    reason: str


class GatesReport(BaseModel):
    evidence: GateDetail
    feasibility: GateDetail
    risk: GateDetail
    duplicate: GateDetail

    def all_passed(self) -> bool:
        return all(
            g.status == GateStatus.PASS
            for g in (self.evidence, self.feasibility, self.risk, self.duplicate)
        )


class SensitivityFlip(BaseModel):
    perturbation: str
    original_verdict: VerdictLabel
    new_verdict: VerdictLabel
    new_score: float


class SensitivityResult(BaseModel):
    runs: int = Field(ge=0)
    flipped: int = Field(ge=0)
    flips: list[SensitivityFlip] = Field(default_factory=list)


class WhatIfOption(BaseModel):
    change: str
    dimension: DimensionName | None = None
    target_score: float | None = Field(default=None, ge=0.0, le=5.0)
    new_score: float
    new_verdict: VerdictLabel
    new_stability: StabilityLabel


class ChallengeObjection(BaseModel):
    dimension: DimensionName
    claim: str
    evidence_ids: list[str] = Field(default_factory=list)
    accepted: bool = False
    critic_reason: str = ""


class GoalWeights(BaseModel):
    demand_pain: float = Field(ge=0.0, le=100.0)
    competition: float = Field(ge=0.0, le=100.0)
    differentiation: float = Field(ge=0.0, le=100.0)
    feasibility: float = Field(ge=0.0, le=100.0)
    risk: float = Field(ge=0.0, le=100.0)
    learning: float = Field(ge=0.0, le=100.0)

    @model_validator(mode="after")
    def validate_sum_100(self) -> GoalWeights:
        total = (
            self.demand_pain
            + self.competition
            + self.differentiation
            + self.feasibility
            + self.risk
            + self.learning
        )
        if abs(total - 100.0) > 1e-4:
            raise ValueError(f"GoalWeights must sum to 100.0, got {total}")
        return self

    def as_dict(self) -> dict[DimensionName, float]:
        return {
            DimensionName.DEMAND_PAIN: self.demand_pain,
            DimensionName.COMPETITION: self.competition,
            DimensionName.DIFFERENTIATION: self.differentiation,
            DimensionName.FEASIBILITY: self.feasibility,
            DimensionName.RISK: self.risk,
            DimensionName.LEARNING: self.learning,
        }


class ThresholdsConfig(BaseModel):
    T_go: float = Field(default=70.0, ge=0.0, le=100.0)
    T_no: float = Field(default=50.0, ge=0.0, le=100.0)
    floor: float = Field(default=1.5, ge=0.0, le=5.0)
    min_confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    min_sources: int = Field(default=3, ge=1)
    min_platforms: int = Field(default=2, ge=1)
    duplicate_diff_override: float = Field(default=3.0, ge=0.0, le=5.0)
    sensitivity_weight_delta: float = Field(default=0.20, gt=0.0, lt=1.0)
    sensitivity_score_delta: float = Field(default=1.0, gt=0.0, le=5.0)
    challenge_penalty: float = Field(default=0.5, ge=0.0, le=5.0)
    challenge_max_penalty: float = Field(default=1.0, ge=0.0, le=5.0)
    challenge_conf_penalty: float = Field(default=0.1, ge=0.0, le=1.0)


class VerdictVersions(BaseModel):
    engine: str = "m11@v1"
    rubrics: str = "r1"
    profile_weights: str = "w1"


class VerdictConfig(BaseModel):
    weights_by_goal: dict[GoalType, GoalWeights]
    thresholds: ThresholdsConfig = Field(default_factory=ThresholdsConfig)
    versions: VerdictVersions = Field(default_factory=VerdictVersions)


class GateInputs(BaseModel):
    n_sources: int = Field(ge=0)
    n_platforms: int = Field(ge=0)
    estimated_hours: float = Field(ge=0.0)
    risk_blocker: str | None = None
    duplicate_product: str | None = None


class VerdictRequest(BaseModel):
    idea_id: str
    version: int = Field(default=1, ge=1)
    run_id: str
    profile: StudentProfile
    scores: list[DimensionScore]
    gate_inputs: GateInputs
    objections: list[ChallengeObjection] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_six_dimensions(self) -> VerdictRequest:
        dims = {s.dimension for s in self.scores}
        expected = set(ALL_DIMENSIONS)
        if dims != expected or len(self.scores) != len(ALL_DIMENSIONS):
            raise ValueError(
                f"VerdictRequest must contain all 6 unique dimensions {sorted(expected)}"
            )
        return self


class VerdictResult(BaseModel):
    idea_id: str
    version: int
    run_id: str
    verdict: VerdictLabel
    stability: StabilityLabel
    score: float
    confidence: float
    gates: GatesReport
    weights: dict[str, float]
    thresholds: dict[str, float]
    scores: list[DimensionScore]
    weakest_dimension: DimensionName | None = None
    reason: str
    what_would_make_go: list[WhatIfOption] = Field(default_factory=list)
    sensitivity: SensitivityResult
    versions: VerdictVersions


class WhatIfRequest(BaseModel):
    verdict_request: VerdictRequest
    override_dimension: DimensionName | None = None
    override_score: float | None = Field(default=None, ge=0.0, le=5.0)
    override_estimated_hours: float | None = Field(default=None, ge=0.0)
    clear_risk_blocker: bool = False
    clear_duplicate_product: bool = False


class WhatIfResponse(BaseModel):
    base_verdict: VerdictResult
    simulated_verdict: VerdictResult
    options: list[WhatIfOption] = Field(default_factory=list)
