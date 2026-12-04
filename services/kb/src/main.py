from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest
from pydantic import BaseModel

from shared.logging import RequestIdMiddleware, configure_logging
from shared.schemas.cards import IdeaCard
from shared.schemas.kb import KBStatsResponse, SearchRequest, SearchResponse
from shared.schemas.scoring import EvidenceItem

from .hybrid import HybridKnowledgeBase

logger = configure_logging("kb")

SEARCH_COUNTER = Counter("kb_search_total", "Total M6 /search queries")
CARDS_GAUGE = Gauge("kb_cards_total", "Total deduplicated cards indexed in M6")
_RESOLVED_FILE = Path(__file__).resolve()
DEFAULT_SNAPSHOT_PATH = (
    _RESOLVED_FILE.parents[3] if len(_RESOLVED_FILE.parents) > 3 else Path("/app")
) / "data" / "snapshot_cards.jsonl.gz"


class IngestRequest(BaseModel):
    cards: list[IdeaCard]


class IngestResponse(BaseModel):
    added: int
    dropped: int
    total_cards: int


def create_app(
    kb: HybridKnowledgeBase | None = None,
    *,
    snapshot_path: str | Path | None = None,
) -> FastAPI:
    active_kb = kb or HybridKnowledgeBase()
    should_autoload = kb is None or snapshot_path is not None
    snap_raw = snapshot_path or os.getenv("KB_SNAPSHOT_PATH") or DEFAULT_SNAPSHOT_PATH
    snap = Path(snap_raw)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if should_autoload and snap.exists() and active_kb.stats().total_cards == 0:
            added, dropped = active_kb.load_snapshot(snap)
            logger.info("Loaded KB snapshot=%s added=%s dropped=%s", snap, added, dropped)
        CARDS_GAUGE.set(active_kb.stats().total_cards)
        yield
        logger.info("M6 Knowledge Base shutting down cleanly")

    application = FastAPI(title="M6 Knowledge Base (RAG)", version="1.0.0", lifespan=lifespan)
    application.state.kb = active_kb
    application.add_middleware(RequestIdMiddleware)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "kb"}

    @application.get("/ready")
    def ready() -> dict[str, object]:
        st = active_kb.stats()
        return {"status": "ready", "total_cards": st.total_cards, "total_chunks": st.total_chunks}

    @application.post("/search", response_model=SearchResponse)
    def search(payload: SearchRequest) -> SearchResponse:
        SEARCH_COUNTER.inc()
        return active_kb.search(payload, mode="hybrid")

    @application.post("/ingest", response_model=IngestResponse)
    def ingest(payload: IngestRequest) -> IngestResponse:
        added, dropped = active_kb.ingest_cards(payload.cards)
        total = active_kb.stats().total_cards
        CARDS_GAUGE.set(total)
        return IngestResponse(added=added, dropped=dropped, total_cards=total)

    @application.get("/cards/{card_id}", response_model=IdeaCard)
    def get_card(card_id: str) -> IdeaCard:
        card = active_kb.get_card(card_id)
        if card is None:
            raise HTTPException(status_code=404, detail=f"Card '{card_id}' not found")
        return card

    @application.get("/evidence", response_model=EvidenceItem)
    def get_evidence_query(evidence_id: str) -> EvidenceItem:
        ev = active_kb.get_evidence(evidence_id)
        if ev is None:
            raise HTTPException(status_code=404, detail=f"Evidence '{evidence_id}' not found")
        return ev

    @application.get("/evidence/{evidence_id}", response_model=EvidenceItem)
    def get_evidence(evidence_id: str) -> EvidenceItem:
        ev = active_kb.get_evidence(evidence_id)
        if ev is None:
            raise HTTPException(status_code=404, detail=f"Evidence '{evidence_id}' not found")
        return ev

    @application.get("/stats", response_model=KBStatsResponse)
    def stats() -> KBStatsResponse:
        return active_kb.stats()

    @application.get("/metrics")
    def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return application


app = create_app()
