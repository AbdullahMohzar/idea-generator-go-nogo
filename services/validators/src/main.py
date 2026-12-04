from __future__ import annotations

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

from shared.logging import RequestIdMiddleware, configure_logging

from .runners import (
    ScorerClient,
    ValidateScoreRequest,
    ValidateScoreResponse,
    run_parallel_validators,
)

logger = configure_logging("validators")
VALIDATOR_RUNS = Counter("validators_runs_total", "Total M9 parallel scoring runs")


def create_app(scorer_client: ScorerClient | None = None) -> FastAPI:
    application = FastAPI(title="M9 Parallel Validation Agents", version="1.0.0")
    application.state.scorer_client = scorer_client or ScorerClient()
    application.add_middleware(RequestIdMiddleware)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "validators"}

    @application.get("/ready")
    def ready() -> dict[str, str]:
        return {"status": "ready"}

    @application.post("/validate/score", response_model=ValidateScoreResponse)
    async def validate_score(payload: ValidateScoreRequest) -> ValidateScoreResponse:
        VALIDATOR_RUNS.inc()
        return await run_parallel_validators(
            payload,
            scorer_client=application.state.scorer_client,
        )

    @application.get("/metrics")
    def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return application


app = create_app()
