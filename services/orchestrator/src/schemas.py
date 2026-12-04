from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from shared.schemas.profile import StudentProfile
from shared.schemas.scoring import DimensionName, EvidenceItem
from shared.schemas.verdict import VerdictRequest, VerdictResult


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    WAITING_FOR_ANSWER = "waiting_for_answer"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    FAILED = "failed"


class DiscoverWorkflowRequest(BaseModel):
    profile: StudentProfile
    niche_wish: str = ""
    max_rounds: int = Field(default=2, ge=1, le=3)
    max_ideas: int = Field(default=3, ge=1, le=6)


class ValidateWorkflowRequest(BaseModel):
    idea_id: str = "idea_custom"
    idea_title: str = Field(min_length=2)
    idea_text: str = Field(min_length=5)
    profile: StudentProfile
    deep_search: bool = False
    estimated_hours: float | None = Field(default=None, gt=0.0)


class AnswerRequest(BaseModel):
    answer: str = Field(min_length=5)


class ApprovalRequest(BaseModel):
    approved: bool


class OrchestratorChallengeRequest(BaseModel):
    run_id: str
    dimension: DimensionName
    claim_to_challenge: str = Field(min_length=3)


class OrchestratorWhatIfRequest(BaseModel):
    run_id: str
    override_dimension: DimensionName | None = None
    override_score: float | None = Field(default=None, ge=0.0, le=5.0)
    override_estimated_hours: float | None = Field(default=None, ge=0.0)
    clear_risk_blocker: bool = False
    clear_duplicate_product: bool = False


class ApprovalPrompt(BaseModel):
    action: str
    estimated_cost_usd: float
    reason: str


class RankedDiscoverItem(BaseModel):
    candidate_id: str
    title: str
    summary: str
    niche: str
    verdict: VerdictResult
    short_reason: str


class RunState(BaseModel):
    run_id: str
    workflow: str  # discover | validate
    status: RunStatus
    current_step: str
    profile: StudentProfile
    idea_id: str | None = None
    idea_title: str | None = None
    idea_text: str | None = None
    niche_wish: str | None = None
    deep_search: bool = False
    estimated_hours: float | None = None
    clarifying_question: str | None = None
    clarifying_answer: str | None = None
    approval_prompt: ApprovalPrompt | None = None
    approved_deep_search: bool | None = None
    evidence_items: list[EvidenceItem] = Field(default_factory=list)
    verdict: VerdictResult | None = None
    verdict_request: VerdictRequest | None = None
    discover_results: list[RankedDiscoverItem] = Field(default_factory=list)
    total_cost_usd: float = 0.0
    tokens_total: int = 0
    error: str | None = None
    created_at: datetime
    updated_at: datetime
