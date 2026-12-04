from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class CardSource(BaseModel):
    card_id: str
    platform: str
    url: str
    fetched_at: datetime


class IdeaCard(BaseModel):
    id: str
    name: str
    summary: str
    problem: str = ""
    customer: str = ""
    niche_tags: list[str] = Field(default_factory=list)
    stage: str = "unknown"
    funding_usd: int | None = Field(default=None, ge=0)
    source: str
    url: str
    published_at: date | None = None
    fetched_at: datetime
    text: str


class NicheSummary(BaseModel):
    id: str
    name: str
    size: int = Field(ge=0)
    trend_slope: float
    trend_label: str = "flat"  # rising | flat | saturated
    top_gaps: list[str] = Field(default_factory=list)
    evidence_card_ids: list[str] = Field(default_factory=list)


class NicheStat(BaseModel):
    niche_id: str
    month: str  # YYYY-MM
    launches: int = Field(ge=0)
    mentions: int = Field(ge=0)


class IngestionRunRecord(BaseModel):
    run_id: str
    source: str
    added: int = Field(ge=0)
    dropped: int = Field(ge=0)
    started_at: datetime
    finished_at: datetime | None = None
