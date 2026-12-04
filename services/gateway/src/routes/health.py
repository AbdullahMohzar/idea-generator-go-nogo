from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from services.gateway.src.deps import AppContainer, get_container

router = APIRouter(tags=["health"])
logger = logging.getLogger("gateway")


@router.get("/health")
def health() -> dict[str, str]:
    """Pure liveness check — never touches Postgres or Redis."""
    return {"status": "ok", "service": "gateway"}


@router.get("/ready")
async def ready(container: AppContainer = Depends(get_container)) -> dict[str, str]:
    """Readiness check — 200 only if both Postgres and Redis respond; 503 otherwise."""
    try:
        await container.db.ping()
    except Exception as exc:
        logger.warning("Readiness check failed on postgres: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="postgres unavailable",
        ) from exc

    try:
        await container.cache.ping()
    except Exception as exc:
        logger.warning("Readiness check failed on redis: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="redis unavailable",
        ) from exc

    return {"status": "ready", "postgres": "ok", "redis": "ok"}


@router.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
