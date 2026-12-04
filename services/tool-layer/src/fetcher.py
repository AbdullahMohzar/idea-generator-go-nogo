from __future__ import annotations

import asyncio
import os
import time
from datetime import UTC, datetime
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

from shared.schemas.tools import FetchRequest, FetchResponse

from .config import AllowlistConfig
from .sanitizer import sanitize_fetched_text


class DomainBlockedError(PermissionError):
    """Raised when a URL's domain is not in the M5 allow-list."""


class RobotsBlockedError(PermissionError):
    """Raised when robots.txt disallows fetching the URL."""


class UpstreamFetchError(RuntimeError):
    """Raised when upstream fails after configured retries."""


class ToolLayerFetcher:
    """Enforces allow-list, robots.txt, rate limits, caching, retries, and sanitization."""

    def __init__(
        self,
        config: AllowlistConfig,
        *,
        http_client: httpx.AsyncClient | None = None,
        github_token: str | None = None,
        max_retries: int = 2,
    ) -> None:
        self.config = config
        self._client = http_client or httpx.AsyncClient(timeout=20.0, follow_redirects=True)
        self._owns_client = http_client is None
        self._github_token = (
            github_token if github_token is not None else os.getenv("GITHUB_TOKEN", "")
        )
        self._max_retries = max_retries
        self._cache: dict[str, tuple[float, FetchResponse]] = {}
        self._robots_cache: dict[str, RobotFileParser] = {}
        self._last_request_ts: dict[str, float] = {}
        self._domain_locks: dict[str, asyncio.Lock] = {}

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def _get_lock(self, domain: str) -> asyncio.Lock:
        if domain not in self._domain_locks:
            self._domain_locks[domain] = asyncio.Lock()
        return self._domain_locks[domain]

    async def _respect_rate_limit(self, domain: str, rps: float) -> None:
        min_interval = 1.0 / max(rps, 0.01)
        lock = self._get_lock(domain)
        async with lock:
            now = time.monotonic()
            last = self._last_request_ts.get(domain, 0.0)
            wait_s = min_interval - (now - last)
            if wait_s > 0:
                await asyncio.sleep(wait_s)
            self._last_request_ts[domain] = time.monotonic()

    async def _check_robots(self, scheme: str, domain: str, url: str) -> None:
        if domain not in self._robots_cache:
            parser = RobotFileParser()
            robots_url = f"{scheme}://{domain}/robots.txt"
            try:
                resp = await self._client.get(
                    robots_url,
                    headers={"User-Agent": self.config.user_agent},
                )
                if resp.status_code == 200:
                    parser.parse(resp.text.splitlines())
                else:
                    parser.parse(["User-agent: *", "Allow: /"])
            except Exception:
                parser.parse(["User-agent: *", "Allow: /"])
            self._robots_cache[domain] = parser

        parser = self._robots_cache[domain]
        if not parser.can_fetch(self.config.user_agent, url):
            raise RobotsBlockedError(f"robots.txt disallows fetching '{url}'")

    async def fetch(self, request: FetchRequest) -> FetchResponse:
        parsed = urlparse(request.url)
        domain = (parsed.hostname or "").lower()
        if parsed.scheme not in ("http", "https") or not domain:
            raise DomainBlockedError(f"Invalid or unsupported URL: {request.url}")

        policy = self.config.domains.get(domain)
        if policy is None:
            raise DomainBlockedError(f"Domain '{domain}' is not in the M5 allow-list.")

        if request.use_cache:
            cached = self._cache.get(request.url)
            if cached is not None:
                expires_at, stored = cached
                if time.monotonic() < expires_at:
                    return stored.model_copy(update={"cache_hit": True, "latency_ms": 0})
                self._cache.pop(request.url, None)

        if policy.respect_robots_txt:
            await self._check_robots(parsed.scheme, domain, request.url)

        headers: dict[str, str] = {
            "User-Agent": self.config.user_agent,
            "Accept": "application/json, text/plain;q=0.9, */*;q=0.8",
        }
        if domain == "api.github.com" and self._github_token:
            headers["Authorization"] = f"Bearer {self._github_token}"

        last_exc: Exception | None = None
        t0 = time.perf_counter()
        response: httpx.Response | None = None

        for attempt in range(self._max_retries + 1):
            await self._respect_rate_limit(domain, policy.requests_per_second)
            try:
                resp = await self._client.get(request.url, headers=headers)
                if resp.status_code in (429, 500, 502, 503, 504) and attempt < self._max_retries:
                    await asyncio.sleep(0.2 * (2**attempt))
                    continue
                response = resp
                break
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt < self._max_retries:
                    await asyncio.sleep(0.2 * (2**attempt))
                    continue
                raise UpstreamFetchError(f"Failed to fetch {request.url}: {exc}") from exc

        if response is None:
            raise UpstreamFetchError(f"Failed to fetch {request.url}: {last_exc}")

        if response.status_code >= 400:
            raise UpstreamFetchError(
                f"Upstream returned HTTP {response.status_code} for {request.url}"
            )

        latency_ms = int((time.perf_counter() - t0) * 1000)
        clean_body, sanitized, flags = sanitize_fetched_text(response.text)
        result = FetchResponse(
            url=request.url,
            source=request.source,
            status_code=response.status_code,
            content_type=response.headers.get("content-type", "application/json"),
            body=clean_body,
            sanitized=sanitized,
            injection_flags=flags,
            cache_hit=False,
            fetched_at=datetime.now(UTC),
            latency_ms=latency_ms,
        )
        if request.use_cache:
            self._cache[request.url] = (
                time.monotonic() + self.config.cache_ttl_seconds,
                result,
            )
        return result
