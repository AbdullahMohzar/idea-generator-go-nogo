"""initial schema for M2 application and M6/M7 knowledge base tables

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-04 21:08:00
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "profiles",
        sa.Column(
            "user_id",
            sa.String(length=64),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("skills", sa.JSON(), nullable=False),
        sa.Column("hours_per_week", sa.Float(), nullable=False),
        sa.Column("weeks_available", sa.Integer(), nullable=False),
        sa.Column("team_size", sa.Integer(), nullable=False),
        sa.Column("compute", sa.String(length=32), nullable=False),
        sa.Column("goal", sa.String(length=32), nullable=False),
        sa.Column("interests", sa.JSON(), nullable=False),
        sa.Column("profile_version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "ideas",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "user_id",
            sa.String(length=64),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ideas_user_id", "ideas", ["user_id"], unique=False)

    op.create_table(
        "idea_versions",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "idea_id",
            sa.String(length=64),
            sa.ForeignKey("ideas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("text_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("idea_id", "version", name="uq_idea_version"),
    )
    op.create_index("ix_idea_versions_idea_id", "idea_versions", ["idea_id"], unique=False)
    op.create_index("ix_idea_versions_text_hash", "idea_versions", ["text_hash"], unique=False)

    op.create_table(
        "verdicts",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "version_id",
            sa.String(length=64),
            sa.ForeignKey("idea_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("verdict", sa.String(length=32), nullable=False),
        sa.Column("stability", sa.String(length=32), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("profile_version", sa.Integer(), nullable=False),
        sa.Column("rubric_version", sa.String(length=32), nullable=False),
        sa.Column("engine_version", sa.String(length=32), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_verdicts_version_id", "verdicts", ["version_id"], unique=False)
    op.create_index("ix_verdicts_run_id", "verdicts", ["run_id"], unique=False)

    op.create_table(
        "dimension_scores",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "verdict_id",
            sa.String(length=64),
            sa.ForeignKey("verdicts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("dimension", sa.String(length=32), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("evidence_ids", sa.JSON(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
    )
    op.create_index("ix_dimension_scores_verdict_id", "dimension_scores", ["verdict_id"])

    op.create_table(
        "approvals",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_approvals_run_id", "approvals", ["run_id"], unique=False)

    op.create_table(
        "traces_index",
        sa.Column("run_id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=True),
        sa.Column("workflow", sa.String(length=32), nullable=False),
        sa.Column("cost_usd", sa.Float(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_traces_index_user_id", "traces_index", ["user_id"], unique=False)

    op.create_table(
        "conversations",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "idea_id",
            sa.String(length=64),
            sa.ForeignKey("ideas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("turns", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_conversations_idea_id", "conversations", ["idea_id"], unique=False)

    op.create_table(
        "niches",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False, unique=True),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("trend_slope", sa.Float(), nullable=False),
        sa.Column("trend_label", sa.String(length=32), nullable=False),
    )

    op.create_table(
        "cards",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("one_liner", sa.Text(), nullable=False),
        sa.Column("problem", sa.Text(), nullable=False),
        sa.Column("customer", sa.Text(), nullable=False),
        sa.Column(
            "niche_id",
            sa.String(length=64),
            sa.ForeignKey("niches.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("niche_tags", sa.JSON(), nullable=False),
        sa.Column("stage", sa.String(length=64), nullable=False),
        sa.Column("funding_usd", sa.Integer(), nullable=True),
        sa.Column("published_at", sa.Date(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
    )
    op.create_index("ix_cards_niche_id", "cards", ["niche_id"], unique=False)

    op.create_table(
        "card_sources",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "card_id",
            sa.String(length=64),
            sa.ForeignKey("cards.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("platform", sa.String(length=64), nullable=False),
        sa.Column("url", sa.String(length=1024), nullable=False, unique=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_card_sources_card_id", "card_sources", ["card_id"], unique=False)
    op.create_index("ix_card_sources_platform", "card_sources", ["platform"], unique=False)

    op.create_table(
        "niche_stats",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "niche_id",
            sa.String(length=64),
            sa.ForeignKey("niches.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("month", sa.String(length=16), nullable=False),
        sa.Column("launches", sa.Integer(), nullable=False),
        sa.Column("mentions", sa.Integer(), nullable=False),
        sa.UniqueConstraint("niche_id", "month", name="uq_niche_month"),
    )
    op.create_index("ix_niche_stats_niche_id", "niche_stats", ["niche_id"], unique=False)

    op.create_table(
        "ingestion_runs",
        sa.Column("run_id", sa.String(length=64), primary_key=True),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("added", sa.Integer(), nullable=False),
        sa.Column("dropped", sa.Integer(), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("ingestion_runs")
    op.drop_table("niche_stats")
    op.drop_table("card_sources")
    op.drop_table("cards")
    op.drop_table("niches")
    op.drop_table("conversations")
    op.drop_table("traces_index")
    op.drop_table("approvals")
    op.drop_table("dimension_scores")
    op.drop_table("verdicts")
    op.drop_table("idea_versions")
    op.drop_table("ideas")
    op.drop_table("profiles")
    op.drop_table("users")
