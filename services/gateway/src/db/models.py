from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


# --- M2 Application Tables (Guide Figure 1) ---


class UserModel(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class ProfileModel(Base):
    __tablename__ = "profiles"

    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    skills: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    hours_per_week: Mapped[float] = mapped_column(Float, default=10.0, nullable=False)
    weeks_available: Mapped[int] = mapped_column(Integer, default=12, nullable=False)
    team_size: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    compute: Mapped[str] = mapped_column(String(32), default="laptop", nullable=False)
    goal: Mapped[str] = mapped_column(String(32), default="portfolio", nullable=False)
    interests: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    profile_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class IdeaModel(Base):
    __tablename__ = "ideas"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="own", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class IdeaVersionModel(Base):
    __tablename__ = "idea_versions"
    __table_args__ = (UniqueConstraint("idea_id", "version", name="uq_idea_version"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    idea_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("ideas.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    text_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class VerdictModel(Base):
    __tablename__ = "verdicts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    version_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("idea_versions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    run_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    verdict: Mapped[str] = mapped_column(String(32), nullable=False)
    stability: Mapped[str] = mapped_column(String(32), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    profile_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    rubric_version: Mapped[str] = mapped_column(String(32), default="r1", nullable=False)
    engine_version: Mapped[str] = mapped_column(String(32), default="m11@v1", nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class DimensionScoreModel(Base):
    __tablename__ = "dimension_scores"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    verdict_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("verdicts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    dimension: Mapped[str] = mapped_column(String(32), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)


class ApprovalModel(Base):
    __tablename__ = "approvals"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class TraceIndexModel(Base):
    __tablename__ = "traces_index"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    workflow: Mapped[str] = mapped_column(String(32), default="validate", nullable=False)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="running", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class ConversationModel(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    idea_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("ideas.id", ondelete="CASCADE"), index=True, nullable=False
    )
    turns: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


# --- M6 & M7 Knowledge Base Metadata Tables (Guide Figure 1) ---


class NicheModel(Base):
    __tablename__ = "niches"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    trend_slope: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    trend_label: Mapped[str] = mapped_column(String(32), default="flat", nullable=False)


class CardModel(Base):
    __tablename__ = "cards"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    one_liner: Mapped[str] = mapped_column(Text, nullable=False)
    problem: Mapped[str] = mapped_column(Text, default="", nullable=False)
    customer: Mapped[str] = mapped_column(Text, default="", nullable=False)
    niche_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("niches.id", ondelete="SET NULL"), index=True, nullable=True
    )
    niche_tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    stage: Mapped[str] = mapped_column(String(64), default="unknown", nullable=False)
    funding_usd: Mapped[int | None] = mapped_column(Integer, nullable=True)
    published_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)


class CardSourceModel(Base):
    __tablename__ = "card_sources"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    card_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("cards.id", ondelete="CASCADE"), index=True, nullable=False
    )
    platform: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    url: Mapped[str] = mapped_column(String(1024), unique=True, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class NicheStatModel(Base):
    __tablename__ = "niche_stats"
    __table_args__ = (UniqueConstraint("niche_id", "month", name="uq_niche_month"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    niche_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("niches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    month: Mapped[str] = mapped_column(String(16), nullable=False)
    launches: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    mentions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class IngestionRunModel(Base):
    __tablename__ = "ingestion_runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    added: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    dropped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
