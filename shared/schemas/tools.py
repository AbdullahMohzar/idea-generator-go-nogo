from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class FetchRequest(BaseModel):
    url: str
    source: str
    use_cache: bool = True


class FetchResponse(BaseModel):
    url: str
    source: str
    status_code: int
    content_type: str = "application/json"
    body: str
    sanitized: bool = False
    injection_flags: list[str] = Field(default_factory=list)
    cache_hit: bool = False
    fetched_at: datetime
    latency_ms: int = Field(default=0, ge=0)
