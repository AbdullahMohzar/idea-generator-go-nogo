from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from services.gateway.src.config import GatewaySettings
from services.gateway.src.db.session import DatabaseManager
from services.gateway.src.metrics import GATEWAY_RATE_LIMIT_REJECTIONS
from services.gateway.src.providers.cache import CacheProvider
from services.gateway.src.providers.rate_limit import RateLimiter
from services.gateway.src.providers.security import decode_access_token
from services.gateway.src.repositories.idea_repo import IdeaRepository
from services.gateway.src.repositories.user_repo import UserRepository
from services.gateway.src.services.auth_service import AuthService
from services.gateway.src.services.idea_service import IdeaService
from services.gateway.src.services.profile_service import ProfileService

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AppContainer:
    settings: GatewaySettings
    db: DatabaseManager
    cache: CacheProvider
    rate_limiter: RateLimiter


def get_container(request: Request) -> AppContainer:
    return request.app.state.container  # type: ignore[no-any-return]


async def enforce_rate_limit(
    request: Request,
    container: AppContainer = Depends(get_container),
) -> None:
    client_host = request.client.host if request.client else "unknown"
    res = await container.rate_limiter.check(
        key=f"ip:{client_host}",
        limit=container.settings.rate_limit_requests,
        window_seconds=container.settings.rate_limit_window_seconds,
    )
    if not res.allowed:
        GATEWAY_RATE_LIMIT_REJECTIONS.inc()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Try again later.",
            headers={"Retry-After": str(res.retry_after_seconds)},
        )


def get_current_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    container: AppContainer = Depends(get_container),
) -> str:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )
    try:
        return decode_access_token(
            credentials.credentials,
            secret=container.settings.jwt_secret,
            algorithm=container.settings.jwt_algorithm,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
        ) from exc


async def get_auth_service(
    container: AppContainer = Depends(get_container),
) -> AsyncIterator[AuthService]:
    async with container.db.session_factory() as session:
        yield AuthService(UserRepository(session), container.settings)


async def get_profile_service(
    container: AppContainer = Depends(get_container),
) -> AsyncIterator[ProfileService]:
    async with container.db.session_factory() as session:
        yield ProfileService(UserRepository(session), container.cache, container.settings)


async def get_idea_service(
    container: AppContainer = Depends(get_container),
) -> AsyncIterator[IdeaService]:
    async with container.db.session_factory() as session:
        yield IdeaService(
            IdeaRepository(session),
            UserRepository(session),
            container.cache,
            container.settings,
        )
