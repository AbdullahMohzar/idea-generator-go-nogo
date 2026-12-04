from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class TraceKind(StrEnum):
    TOOL_CALL = "tool_call"
    LLM_CALL = "llm_call"
    DECISION = "decision"


class TraceRecord(BaseModel):
    run_id: str
    step_id: int = Field(ge=0)
    parent_step: int | None = None
    agent: str
    kind: TraceKind
    tool: str | None = None
    input: str = ""
    output: str = ""
    tokens_in: int = Field(default=0, ge=0)
    tokens_out: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0.0)
    latency_ms: int = Field(default=0, ge=0)
    retries: int = Field(default=0, ge=0)
    model: str | None = None
    cache_hit: bool = False
    error: str | None = None
    ts: datetime


class RunEvent(BaseModel):
    run_id: str
    status: str
    agent: str
    step: str
    message: str
    cost_usd: float = 0.0
    tokens_total: int = 0
    cache_hit: bool = False
    ts: datetime
