from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from shared.schemas.profile import StudentProfile
from shared.schemas.scoring import DimensionName
from shared.schemas.verdict import VerdictResult


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: str
    email: str
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    profile: StudentProfile


class CreateIdeaRequest(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    text: str = Field(min_length=10, max_length=10000)
    source: str = Field(default="own", pattern="^(own|generated)$")


class IdeaVersionDetail(BaseModel):
    id: str
    idea_id: str
    version: int
    text: str
    text_hash: str
    created_at: datetime


class IdeaSummary(BaseModel):
    id: str
    user_id: str
    title: str
    source: str
    latest_version: int
    latest_verdict: str | None = None
    latest_score: float | None = None
    created_at: datetime


class SaveVerdictRequest(BaseModel):
    version: int = Field(ge=1)
    verdict: VerdictResult


class CachedVerdictEnvelope(BaseModel):
    cache_hit: bool
    cache_key: str
    verdict: VerdictResult


class IdeaDimensionComparison(BaseModel):
    dimension: DimensionName
    idea_a_score: float | None = None
    idea_b_score: float | None = None
    delta: float | None = None


class IdeaComparisonResponse(BaseModel):
    idea_a_id: str
    idea_a_title: str
    idea_a_verdict: str | None = None
    idea_a_score: float | None = None
    idea_b_id: str
    idea_b_title: str
    idea_b_verdict: str | None = None
    idea_b_score: float | None = None
    dimensions: list[IdeaDimensionComparison]
