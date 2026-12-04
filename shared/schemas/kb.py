from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field

from shared.schemas.scoring import EvidenceItem


class SearchFilters(BaseModel):
    date_from: date | None = None
    date_to: date | None = None
    sources: list[str] = Field(default_factory=list)
    niches: list[str] = Field(default_factory=list)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=10, ge=1, le=50)
    filters: SearchFilters = Field(default_factory=SearchFilters)


class SearchResponse(BaseModel):
    query: str
    items: list[EvidenceItem]
    total_candidates: int = Field(ge=0)
    cache_hit: bool = False


class KBStatsResponse(BaseModel):
    total_cards: int = Field(ge=0)
    total_chunks: int = Field(ge=0)
    cards_by_source: dict[str, int] = Field(default_factory=dict)
    latest_fetched_at: datetime | None = None
    niche_count: int = Field(ge=0)
