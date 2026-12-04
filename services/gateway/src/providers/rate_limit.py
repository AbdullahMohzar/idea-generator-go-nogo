from __future__ import annotations

import time
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass

import redis.asyncio as aioredis


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    remaining: int
    retry_after_seconds: int


class RateLimiter(ABC):
    @abstractmethod
    async def check(self, key: str, limit: int, window_seconds: int) -> RateLimitResult:
        raise NotImplementedError


class RedisRateLimiter(RateLimiter):
    def __init__(self, redis_client: aioredis.Redis) -> None:
        self._client = redis_client

    async def check(self, key: str, limit: int, window_seconds: int) -> RateLimitResult:
        redis_key = f"rl:{key}"
        count = int(await self._client.incr(redis_key))
        if count == 1:
            await self._client.expire(redis_key, window_seconds)
        ttl = int(await self._client.ttl(redis_key))
        retry_after = max(1, ttl if ttl > 0 else window_seconds)
        allowed = count <= limit
        return RateLimitResult(
            allowed=allowed,
            remaining=max(0, limit - count),
            retry_after_seconds=0 if allowed else retry_after,
        )


class InMemoryRateLimiter(RateLimiter):
    """Sliding-window in-memory rate limiter for fast isolated tests."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = {}

    async def check(self, key: str, limit: int, window_seconds: int) -> RateLimitResult:
        now = time.monotonic()
        cutoff = now - window_seconds
        bucket = self._buckets.setdefault(key, deque())
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            oldest = bucket[0]
            retry_after = max(1, int(window_seconds - (now - oldest)) + 1)
            return RateLimitResult(
                allowed=False,
                remaining=0,
                retry_after_seconds=retry_after,
            )
        bucket.append(now)
        return RateLimitResult(
            allowed=True,
            remaining=max(0, limit - len(bucket)),
            retry_after_seconds=0,
        )
