from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from services.verdict.src.config import load_verdict_config
from services.verdict.src.engine import compute_verdict, simulate_what_if
from shared.logging import RequestIdMiddleware, configure_logging
from shared.schemas.verdict import (
    VerdictConfig,
    VerdictRequest,
    VerdictResult,
    WhatIfRequest,
    WhatIfResponse,
)

logger = configure_logging("verdict")

REQUEST_COUNT = Counter(
    "verdict_requests_total",
    "Total requests handled by M11 Verdict Engine",
    ["endpoint", "verdict"],
)
REQUEST_LATENCY = Histogram(
    "verdict_request_duration_seconds",
    "Latency of M11 Verdict Engine requests",
    ["endpoint"],
)

_verdict_config: VerdictConfig | None = None


def get_config() -> VerdictConfig:
    global _verdict_config
    if _verdict_config is None:
        _verdict_config = load_verdict_config()
    return _verdict_config


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    global _verdict_config
    _verdict_config = load_verdict_config()
    logger.info("M11 Verdict Engine started (engine=%s)", _verdict_config.versions.engine)
    yield
    logger.info("M11 Verdict Engine shutting down cleanly")


app = FastAPI(title="M11 Verdict Engine", version="1.0.0", lifespan=lifespan)
app.add_middleware(RequestIdMiddleware)


@app.middleware("http")
async def metrics_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    start = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - start
    if request.url.path in ("/verdict", "/whatif"):
        REQUEST_LATENCY.labels(endpoint=request.url.path).observe(elapsed)
    return response


@app.get("/health")
def health() -> dict[str, str]:
    """Pure liveness probe: never touches external dependencies."""
    return {"status": "ok", "service": "verdict"}


@app.get("/ready")
def ready() -> dict[str, str]:
    """Readiness probe: confirms ConfigMap rules are loaded and valid."""
    try:
        cfg = get_config()
    except Exception as exc:
        logging.getLogger("verdict").error("Readiness failed: %s", exc)
        raise HTTPException(status_code=503, detail=f"Config not ready: {exc}") from exc
    return {"status": "ready", "engine": cfg.versions.engine}


@app.post("/verdict", response_model=VerdictResult)
def verdict_endpoint(payload: VerdictRequest) -> VerdictResult:
    cfg = get_config()
    result = compute_verdict(payload, cfg)
    REQUEST_COUNT.labels(endpoint="/verdict", verdict=result.verdict.value).inc()
    return result


@app.post("/whatif", response_model=WhatIfResponse)
def whatif_endpoint(payload: WhatIfRequest) -> WhatIfResponse:
    cfg = get_config()
    result = simulate_what_if(payload, cfg)
    REQUEST_COUNT.labels(
        endpoint="/whatif", verdict=result.simulated_verdict.verdict.value
    ).inc()
    return result


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
