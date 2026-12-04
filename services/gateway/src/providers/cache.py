from __future__ import annotations

import json
import time
from abc import ABC, abstractmethod
from typing import Any

import redis.asyncio as aioredis


def make_verdict_cache_key(
    *,
    idea_hash: str,
    profile_version: int,
    rubric_version: str,
    engine_version: str,
) -> str:
    """Versioned cache key so profile or rubric changes immediately miss stale entries."""
    return (
        f"verdict:ih={idea_hash}:pv={profile_version}"
        f":rv={rubric_version}:ev={engine_version}"
    )


def make_profile_cache_key(*, user_id: str, profile_version: int) -> str:
    return f"profile:u={user_id}:pv={profile_version}"


class CacheProvider(ABC):
    @abstractmethod
    async def get_json(self, key: str) -> dict[str, Any] | None:
        raise NotImplementedError

    @abstractmethod
    async def set_json(self, key: str, value: dict[str, Any], ttl_seconds: int) -> None:
        raise NotImplementedError

    @abstractmethod
    async def delete(self, key: str) -> None:
        raise NotImplementedError

    @abstractmethod
    async def ping(self) -> None:
        raise NotImplementedError

    @abstractmethod
    async def close(self) -> None:
        raise NotImplementedError


class RedisCacheProvider(CacheProvider):
    def __init__(self, redis_client: aioredis.Redis) -> None:
        self._client = redis_client

    async def get_json(self, key: str) -> dict[str, Any] | None:
        raw = await self._client.get(key)
        if raw is None:
            return None
        loaded = json.loads(raw)
        if not isinstance(loaded, dict):
            return None
        return loaded

    async def set_json(self, key: str, value: dict[str, Any], ttl_seconds: int) -> None:
        await self._client.set(key, json.dumps(value), ex=ttl_seconds)

    async def delete(self, key: str) -> None:
        await self._client.delete(key)

    async def ping(self) -> None:
        await self._client.ping()

    async def close(self) -> None:
        await self._client.aclose()


class InMemoryCacheProvider(CacheProvider):
    """Deterministic in-memory cache with TTL for unit and API tests."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[float, str]] = {}

    async def get_json(self, key: str) -> dict[str, Any] | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, raw = entry
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            return None
        loaded = json.loads(raw)
        return loaded if isinstance(loaded, dict) else None

    async def set_json(self, key: str, value: dict[str, Any], ttl_seconds: int) -> None:
        self._store[key] = (time.monotonic() + ttl_seconds, json.dumps(value))

    async def delete(self, key: str) -> None:
        self._store.pop(key, None)

    async def ping(self) -> None:
        return None

    async def close(self) -> None:
        self._store.clear()
