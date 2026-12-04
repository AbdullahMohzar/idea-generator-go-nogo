from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

from shared.logging import RequestIdMiddleware, configure_logging
from shared.schemas.tools import FetchRequest, FetchResponse

from .config import load_allowlist_config
from .fetcher import (
    DomainBlockedError,
    RobotsBlockedError,
    ToolLayerFetcher,
    UpstreamFetchError,
)

logger = configure_logging("tool-layer")

FETCH_COUNTER = Counter(
    "tool_layer_fetch_total",
    "Total M5 /fetch requests",
    ["source", "status", "cache_hit"],
)
BLOCKED_COUNTER = Counter(
    "tool_layer_blocked_total",
    "Total requests blocked by allow-list or robots.txt",
    ["reason"],
)
SANITIZED_COUNTER = Counter(
    "tool_layer_sanitized_injections_total",
    "Total fetched payloads containing sanitized prompt injections or active markup",
)


def create_app(fetcher: ToolLayerFetcher | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        if application.state.fetcher is None:
            cfg = load_allowlist_config()
            application.state.fetcher = ToolLayerFetcher(cfg)
            application.state.owns_fetcher = True
        logger.info("M5 Tool Layer started")
        yield
        if application.state.owns_fetcher and application.state.fetcher is not None:
            await application.state.fetcher.close()
        logger.info("M5 Tool Layer shut down cleanly")

    application = FastAPI(title="M5 Tool Layer", version="1.0.0", lifespan=lifespan)
    application.state.fetcher = fetcher
    application.state.owns_fetcher = False
    application.add_middleware(RequestIdMiddleware)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "tool-layer"}

    @application.get("/ready")
    def ready() -> dict[str, object]:
        active: ToolLayerFetcher | None = application.state.fetcher
        if active is None:
            raise HTTPException(status_code=503, detail="Fetcher not initialized")
        return {"status": "ready", "allowed_domains": list(active.config.domains.keys())}

    @application.post("/fetch", response_model=FetchResponse)
    async def fetch_url(payload: FetchRequest) -> FetchResponse:
        active: ToolLayerFetcher | None = application.state.fetcher
        if active is None:
            active = ToolLayerFetcher(load_allowlist_config())
            application.state.fetcher = active

        try:
            res = await active.fetch(payload)
        except DomainBlockedError as exc:
            BLOCKED_COUNTER.labels(reason="allowlist").inc()
            FETCH_COUNTER.labels(source=payload.source, status="403", cache_hit="false").inc()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except RobotsBlockedError as exc:
            BLOCKED_COUNTER.labels(reason="robots").inc()
            FETCH_COUNTER.labels(source=payload.source, status="403", cache_hit="false").inc()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except UpstreamFetchError as exc:
            FETCH_COUNTER.labels(source=payload.source, status="502", cache_hit="false").inc()
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

        if res.sanitized:
            SANITIZED_COUNTER.inc()
            logger.warning(
                "Sanitized prompt-injection/markup flags=%s url=%s",
                res.injection_flags,
                res.url,
            )
        FETCH_COUNTER.labels(
            source=payload.source,
            status=str(res.status_code),
            cache_hit=str(res.cache_hit).lower(),
        ).inc()
        return res

    @application.get("/metrics")
    def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return application


app = create_app()
