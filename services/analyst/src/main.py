from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from pydantic import BaseModel

from shared.logging import RequestIdMiddleware, configure_logging
from shared.schemas.cards import IdeaCard

from .analyzer import NicheAnalysisReport, analyze_cards, load_cards_from_default_snapshot

logger = configure_logging("analyst")
ANALYZE_COUNTER = Counter("analyst_runs_total", "Total M7 /analyze calls")


class AnalyzeRequest(BaseModel):
    cards: list[IdeaCard]
    top_niches: int = 20


def create_app(initial_report: NicheAnalysisReport | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        if application.state.report is None:
            cards = load_cards_from_default_snapshot()
            application.state.report = analyze_cards(cards) if cards else NicheAnalysisReport(
                niches=[], stats=[], gaps=[]
            )
        logger.info(
            "M7 Analyst started with %d niches",
            len(application.state.report.niches),
        )
        yield

    application = FastAPI(title="M7 Niche & Trend Analyst", version="1.0.0", lifespan=lifespan)
    application.state.report = initial_report
    application.add_middleware(RequestIdMiddleware)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "analyst"}

    @application.get("/ready")
    def ready() -> dict[str, object]:
        rep: NicheAnalysisReport | None = application.state.report
        return {"status": "ready", "niches_loaded": len(rep.niches) if rep else 0}

    @application.post("/analyze", response_model=NicheAnalysisReport)
    def analyze(payload: AnalyzeRequest) -> NicheAnalysisReport:
        ANALYZE_COUNTER.inc()
        report = analyze_cards(payload.cards, top_niches=payload.top_niches)
        application.state.report = report
        return report

    @application.get("/niches")
    def niches() -> dict[str, object]:
        rep: NicheAnalysisReport = application.state.report or NicheAnalysisReport(
            niches=[], stats=[], gaps=[]
        )
        return {"niches": rep.niches, "stats": rep.stats}

    @application.get("/gaps")
    def gaps() -> dict[str, object]:
        rep: NicheAnalysisReport = application.state.report or NicheAnalysisReport(
            niches=[], stats=[], gaps=[]
        )
        return {"gaps": rep.gaps}

    @application.get("/metrics")
    def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return application


app = create_app()
