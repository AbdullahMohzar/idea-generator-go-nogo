from __future__ import annotations

from pydantic import BaseModel, Field

from shared.schemas.cards import NicheSummary
from shared.schemas.profile import StudentProfile
from shared.schemas.scoring import DimensionName, EvidenceItem
from shared.schemas.verdict import ChallengeObjection


class SkepticObjection(BaseModel):
    claim: str
    dimension: DimensionName
    evidence_ids: list[str] = Field(default_factory=list)
    fatal: bool = False
    supported_by_critic: bool = False
    critic_reason: str = ""


class IdeaCandidate(BaseModel):
    candidate_id: str
    title: str
    summary: str
    niche: str
    estimated_hours: float = Field(gt=0.0)
    gap_notes: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    objections: list[SkepticObjection] = Field(default_factory=list)
    dropped: bool = False
    drop_reason: str | None = None


class DebateRoundLog(BaseModel):
    round_number: int = Field(ge=1, le=3)
    proposed_count: int = Field(ge=0)
    surviving_count: int = Field(ge=0)
    dropped_count: int = Field(ge=0)
    discarded_unsupported_objections: int = Field(ge=0)


class DebateRequest(BaseModel):
    profile: StudentProfile
    niche_wish: str = ""
    niches: list[NicheSummary] = Field(default_factory=list)
    evidence_items: list[EvidenceItem] = Field(default_factory=list)
    max_rounds: int = Field(default=2, ge=1, le=3)
    max_ideas: int = Field(default=5, ge=1, le=10)


class DebateResponse(BaseModel):
    rounds_run: int = Field(ge=1, le=3)
    round_logs: list[DebateRoundLog]
    survivors: list[IdeaCandidate]
    dropped: list[IdeaCandidate]


class ChallengeRequest(BaseModel):
    idea_title: str
    idea_text: str
    dimension: DimensionName
    claim_to_challenge: str
    evidence_items: list[EvidenceItem] = Field(default_factory=list)


class ChallengeResponse(BaseModel):
    objection: ChallengeObjection
    defended: bool
    summary: str
