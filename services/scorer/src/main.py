from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

from shared.logging import RequestIdMiddleware, configure_logging
from shared.schemas.scoring import DimensionScore, ScoreRequest

from .rubrics import load_rubrics
from .scorer import RubricScorerService

logger = configure_logging("scorer")

SCORER_REQUESTS = Counter(
    "scorer_requests_total",
    "Total M10 /score requests",
    ["dimension", "model"],
)
SCORER_RETRIES = Counter(
    "scorer_retries_total",
    "Total M10 retries on invalid primary output",
    ["dimension"],
)
SCORER_FALLBACKS = Counter(
    "scorer_fallbacks_total",
    "Total M10 fallbacks from primary model to hosted/calibrated fallback",
    ["dimension"],
)


def create_app(service: RubricScorerService | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        if application.state.scorer is None:
            rubrics = load_rubrics()
            application.state.scorer = RubricScorerService(rubrics)
        logger.info(
            "M10 Scoring Model Server started (%d rubrics loaded)",
            len(application.state.scorer.rubrics),
        )
        yield

    application = FastAPI(title="M10 Scoring Model Server", version="1.0.0", lifespan=lifespan)
    application.state.scorer = service
    application.add_middleware(RequestIdMiddleware)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "scorer"}

    @application.get("/ready")
    def ready() -> dict[str, object]:
        svc: RubricScorerService | None = application.state.scorer
        if svc is None:
            svc = RubricScorerService(load_rubrics())
            application.state.scorer = svc
        return {
            "status": "ready",
            "active_model": svc.active_model_name,
            "rubrics": [f"{k.value}@v{v.version}" for k, v in svc.rubrics.items()],
        }

    @application.post("/score", response_model=DimensionScore)
    async def score(payload: ScoreRequest, response: Response) -> DimensionScore:
        svc: RubricScorerService | None = application.state.scorer
        if svc is None:
            svc = RubricScorerService(load_rubrics())
            application.state.scorer = svc

        dim_score, fallback_used, retries = await svc.score(payload)
        SCORER_REQUESTS.labels(dimension=payload.dimension.value, model=dim_score.model).inc()
        if retries > 0:
            SCORER_RETRIES.labels(dimension=payload.dimension.value).inc(retries)
        if fallback_used:
            SCORER_FALLBACKS.labels(dimension=payload.dimension.value).inc()
        response.headers["X-Fallback-Used"] = str(fallback_used).lower()
        response.headers["X-Retries"] = str(retries)
        return dim_score

    @application.get("/metrics")
    def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return application


app = create_app()
