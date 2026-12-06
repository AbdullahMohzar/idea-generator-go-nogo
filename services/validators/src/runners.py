from __future__ import annotations

import asyncio
import os
import time
from typing import Protocol

import httpx
from pydantic import BaseModel, Field

from shared.schemas.profile import StudentProfile
from shared.schemas.scoring import DimensionName, DimensionScore, EvidenceItem, ScoreRequest
from shared.schemas.verdict import GateInputs

from .features import (
    build_gate_inputs,
    compute_competition_features,
    compute_demand_features,
    compute_feasibility_learning_features,
    compute_risk_features,
)


class LocalScorerLike(Protocol):
    async def score(self, request: ScoreRequest) -> tuple[DimensionScore, bool, int]:
        ...


class ValidateScoreRequest(BaseModel):
    idea_title: str = Field(min_length=2)
    idea_text: str = Field(min_length=5)
    profile: StudentProfile
    evidence_items: list[EvidenceItem] = Field(default_factory=list)
    estimated_hours: float | None = Field(default=None, gt=0.0)
    rubric_version_tag: str = "r1"


class ValidateScoreResponse(BaseModel):
    scores: list[DimensionScore]
    gate_inputs: GateInputs
    computed_features: dict[str, dict[str, float | int | str | bool]]
    latency_ms: int
    fallback_count: int


class ScorerClient:
    """Calls M10 POST /score over HTTP or delegates to an injected local scorer."""

    def __init__(
        self,
        *,
        scorer_url: str | None = None,
        local_scorer: LocalScorerLike | None = None,
    ) -> None:
        resolved = scorer_url or os.getenv("SCORER_URL") or "http://scorer:8000"
        self._scorer_url = resolved.rstrip("/")
        self._local_scorer = local_scorer

    async def score_dimension(self, request: ScoreRequest) -> tuple[DimensionScore, bool]:
        if self._local_scorer is not None:
            dim_score, fallback_used, _ = await self._local_scorer.score(request)
            return dim_score, fallback_used

        async with httpx.AsyncClient(timeout=600.0) as client:
            resp = await client.post(
                f"{self._scorer_url}/score",
                json=request.model_dump(mode="json"),
            )
            resp.raise_for_status()
            fb = resp.headers.get("X-Fallback-Used", "false").lower() == "true"
            return DimensionScore.model_validate(resp.json()), fb


async def run_parallel_validators(
    req: ValidateScoreRequest,
    *,
    scorer_client: ScorerClient,
) -> ValidateScoreResponse:
    """Runs all 4 specialized scorers concurrently via asyncio.gather."""
    t0 = time.perf_counter()

    demand_feats = compute_demand_features(req.evidence_items)
    comp_feats, duplicate_product = compute_competition_features(
        req.idea_title, req.idea_text, req.evidence_items
    )
    feas_feats, est_hours = compute_feasibility_learning_features(
        req.idea_text, req.profile, estimated_hours=req.estimated_hours
    )
    risk_feats, risk_blocker = compute_risk_features(req.idea_text, req.evidence_items)

    async def score_demand_pain() -> list[tuple[DimensionScore, bool]]:
        s = await scorer_client.score_dimension(
            ScoreRequest(
                idea_title=req.idea_title,
                idea_text=req.idea_text,
                dimension=DimensionName.DEMAND_PAIN,
                rubric_version="demand_pain@v1",
                evidence=req.evidence_items,
                features=demand_feats,
            )
        )
        return [s]

    async def score_competition_diff() -> list[tuple[DimensionScore, bool]]:
        comp_task = scorer_client.score_dimension(
            ScoreRequest(
                idea_title=req.idea_title,
                idea_text=req.idea_text,
                dimension=DimensionName.COMPETITION,
                rubric_version="competition@v1",
                evidence=req.evidence_items,
                features=comp_feats,
            )
        )
        diff_task = scorer_client.score_dimension(
            ScoreRequest(
                idea_title=req.idea_title,
                idea_text=req.idea_text,
                dimension=DimensionName.DIFFERENTIATION,
                rubric_version="differentiation@v1",
                evidence=req.evidence_items,
                features=comp_feats,
            )
        )
        c, d = await asyncio.gather(comp_task, diff_task)
        return [c, d]

    async def score_feasibility_learning() -> list[tuple[DimensionScore, bool]]:
        feas_task = scorer_client.score_dimension(
            ScoreRequest(
                idea_title=req.idea_title,
                idea_text=req.idea_text,
                dimension=DimensionName.FEASIBILITY,
                rubric_version="feasibility@v1",
                evidence=req.evidence_items,
                features=feas_feats,
            )
        )
        learn_task = scorer_client.score_dimension(
            ScoreRequest(
                idea_title=req.idea_title,
                idea_text=req.idea_text,
                dimension=DimensionName.LEARNING,
                rubric_version="learning@v1",
                evidence=req.evidence_items,
                features=feas_feats,
            )
        )
        f_score, l_score = await asyncio.gather(feas_task, learn_task)
        return [f_score, l_score]

    async def score_risk() -> list[tuple[DimensionScore, bool]]:
        r = await scorer_client.score_dimension(
            ScoreRequest(
                idea_title=req.idea_title,
                idea_text=req.idea_text,
                dimension=DimensionName.RISK,
                rubric_version="risk@v1",
                evidence=req.evidence_items,
                features=risk_feats,
            )
        )
        return [r]

    # Run all 4 M9 validation scorers in parallel
    grouped = await asyncio.gather(
        score_demand_pain(),
        score_competition_diff(),
        score_feasibility_learning(),
        score_risk(),
    )

    flat_results = [pair for group in grouped for pair in group]
    scores = [pair[0] for pair in flat_results]
    fallback_count = sum(1 for _, fb in flat_results if fb)
    gate_inputs = build_gate_inputs(
        evidence=req.evidence_items,
        estimated_hours=est_hours,
        risk_blocker=risk_blocker,
        duplicate_product=duplicate_product,
    )

    return ValidateScoreResponse(
        scores=scores,
        gate_inputs=gate_inputs,
        computed_features={
            "demand_pain": demand_feats,
            "competition_differentiation": comp_feats,
            "feasibility_learning": feas_feats,
            "risk": risk_feats,
        },
        latency_ms=int((time.perf_counter() - t0) * 1000),
        fallback_count=fallback_count,
    )
