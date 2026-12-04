from __future__ import annotations

from services.gateway.src.config import GatewaySettings
from services.gateway.src.metrics import GATEWAY_CACHE_EVENTS
from services.gateway.src.providers.cache import CacheProvider, make_profile_cache_key
from services.gateway.src.repositories.user_repo import UserRepository
from services.gateway.src.services.errors import NotFoundError
from shared.schemas.profile import StudentProfile, StudentProfileUpdate


class ProfileService:
    def __init__(
        self,
        user_repo: UserRepository,
        cache: CacheProvider,
        settings: GatewaySettings,
    ) -> None:
        self._user_repo = user_repo
        self._cache = cache
        self._settings = settings

    async def get_profile(self, user_id: str) -> tuple[StudentProfile, bool]:
        model = await self._user_repo.get_profile(user_id)
        if model is None:
            raise NotFoundError(f"Profile not found for user '{user_id}'.")

        key = make_profile_cache_key(user_id=user_id, profile_version=model.profile_version)
        cached = await self._cache.get_json(key)
        if cached is not None:
            GATEWAY_CACHE_EVENTS.labels(kind="profile", outcome="hit").inc()
            return StudentProfile.model_validate(cached), True

        GATEWAY_CACHE_EVENTS.labels(kind="profile", outcome="miss").inc()
        schema = self._user_repo.to_schema(model)
        await self._cache.set_json(
            key,
            schema.model_dump(mode="json"),
            self._settings.cache_ttl_seconds,
        )
        return schema, False

    async def update_profile(
        self,
        user_id: str,
        patch: StudentProfileUpdate,
    ) -> StudentProfile:
        previous = await self._user_repo.get_profile(user_id)
        if previous is not None:
            old_key = make_profile_cache_key(
                user_id=user_id,
                profile_version=previous.profile_version,
            )
            await self._cache.delete(old_key)

        updated = await self._user_repo.upsert_profile(user_id, patch)
        schema = self._user_repo.to_schema(updated)
        # Note: intentionally do NOT pre-warm cache so the next GET observes MISS -> HIT cleanly,
        # or invalidate old version key so subsequent reads reflect the incremented profile_version.
        return schema
