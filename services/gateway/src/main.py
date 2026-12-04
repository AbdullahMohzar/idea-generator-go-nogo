from __future__ import annotations

import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from services.gateway.src.config import GatewaySettings
from services.gateway.src.db.session import DatabaseManager
from services.gateway.src.deps import AppContainer
from services.gateway.src.metrics import GATEWAY_REQUEST_COUNT, GATEWAY_REQUEST_LATENCY
from services.gateway.src.providers.cache import CacheProvider, RedisCacheProvider
from services.gateway.src.providers.rate_limit import RateLimiter, RedisRateLimiter
from services.gateway.src.routes import auth, health, ideas, profile, workflows
from shared.logging import RequestIdMiddleware, configure_logging

logger = configure_logging("gateway")


def create_app(
    *,
    settings: GatewaySettings | None = None,
    db: DatabaseManager | None = None,
    cache: CacheProvider | None = None,
    rate_limiter: RateLimiter | None = None,
) -> FastAPI:
    cfg = settings or GatewaySettings()
    db_mgr = db or DatabaseManager(cfg.database_url)
    owns_redis = cache is None or rate_limiter is None
    redis_client = (
        aioredis.from_url(cfg.redis_url, decode_responses=True) if owns_redis else None
    )
    cache_provider: CacheProvider = cache or RedisCacheProvider(redis_client)  # type: ignore[arg-type]
    limiter_provider: RateLimiter = rate_limiter or RedisRateLimiter(redis_client)  # type: ignore[arg-type]

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        logger.info("M1/M2 API Gateway started")
        yield
        logger.info("M1/M2 API Gateway shutting down cleanly")
        await cache_provider.close()
        await db_mgr.close()

    application = FastAPI(title="M1/M2 API Gateway", version="1.0.0", lifespan=lifespan)
    application.state.container = AppContainer(
        settings=cfg,
        db=db_mgr,
        cache=cache_provider,
        rate_limiter=limiter_provider,
    )

    application.add_middleware(RequestIdMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def metrics_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        elapsed = time.perf_counter() - start
        path = request.url.path
        if path != "/metrics":
            GATEWAY_REQUEST_COUNT.labels(
                method=request.method,
                path=path,
                status=str(response.status_code),
            ).inc()
            GATEWAY_REQUEST_LATENCY.labels(method=request.method, path=path).observe(elapsed)
        return response

    application.include_router(health.router)
    application.include_router(auth.router)
    application.include_router(profile.router)
    application.include_router(ideas.router)
    application.include_router(workflows.router)
    return application


app = create_app()
