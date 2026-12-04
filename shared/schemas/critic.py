from __future__ import annotations

from pydantic import BaseModel, Field

from shared.schemas.scoring import EvidenceItem


class ClaimItem(BaseModel):
    claim_id: str
    text: str
    evidence_ids: list[str] = Field(default_factory=list)


class CriticCheckRequest(BaseModel):
    claims: list[ClaimItem]
    evidence_items: list[EvidenceItem] = Field(default_factory=list)


class ClaimVerdict(BaseModel):
    claim_id: str
    supported: bool
    verified_evidence_ids: list[str] = Field(default_factory=list)
    reason: str


class CriticCheckResponse(BaseModel):
    results: list[ClaimVerdict]
    all_supported: bool
