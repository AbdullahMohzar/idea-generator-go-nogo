from __future__ import annotations

import asyncio
import contextlib
import os
from typing import Any

import httpx

from shared.schemas.trace import TraceRecord

_RETRYABLE_STATUS = {502, 503, 504}


class DownstreamClients:
    """HTTP clients for M6-M13 microservices; supports ASGITransport injection in tests."""

    def __init__(
        self,
        *,
        kb_client: httpx.AsyncClient | None = None,
        analyst_client: httpx.AsyncClient | None = None,
        ideation_client: httpx.AsyncClient | None = None,
        validators_client: httpx.AsyncClient | None = None,
        verdict_client: httpx.AsyncClient | None = None,
        critic_client: httpx.AsyncClient | None = None,
        agentops_client: httpx.AsyncClient | None = None,
        scouts_client: httpx.AsyncClient | None = None,
        max_retries: int = 2,
    ) -> None:
        self._max_retries = max_retries
        self._urls = {
            "kb": os.getenv("KB_URL", "http://kb:8000").rstrip("/"),
            "analyst": os.getenv("ANALYST_URL", "http://analyst:8000").rstrip("/"),
            "ideation": os.getenv("IDEATION_URL", "http://ideation:8000").rstrip("/"),
            "validators": os.getenv("VALIDATORS_URL", "http://validators:8000").rstrip("/"),
            "verdict": os.getenv("VERDICT_URL", "http://verdict:8000").rstrip("/"),
            "critic": os.getenv("CRITIC_URL", "http://critic:8000").rstrip("/"),
            "agentops": os.getenv("AGENTOPS_URL", "http://agentops:8000").rstrip("/"),
            "scouts": os.getenv("SCOUTS_URL", "http://scouts:8000").rstrip("/"),
        }
        self._injected: dict[str, httpx.AsyncClient | None] = {
            "kb": kb_client,
            "analyst": analyst_client,
            "ideation": ideation_client,
            "validators": validators_client,
            "verdict": verdict_client,
            "critic": critic_client,
            "agentops": agentops_client,
            "scouts": scouts_client,
        }

    async def _post(
        self,
        service: str,
        path: str,
        payload: dict[str, Any],
        *,
        timeout: float = 25.0,
    ) -> dict[str, Any]:
        injected = self._injected.get(service)
        if injected is not None:
            resp = await injected.post(path, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, dict) else {"data": data}

        url = f"{self._urls[service]}{path}"
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    resp = await client.post(url, json=payload)
                    if resp.status_code in _RETRYABLE_STATUS and attempt < self._max_retries:
                        await asyncio.sleep(0.2 * (attempt + 1))
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    return data if isinstance(data, dict) else {"data": data}
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                last_exc = exc
                if attempt < self._max_retries:
                    await asyncio.sleep(0.2 * (attempt + 1))
                    continue
                raise
        assert last_exc is not None
        raise last_exc

    async def _get(self, service: str, path: str, *, timeout: float = 15.0) -> dict[str, Any]:
        injected = self._injected.get(service)
        if injected is not None:
            resp = await injected.get(path)
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, dict) else {"data": data}

        url = f"{self._urls[service]}{path}"
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    resp = await client.get(url)
                    if resp.status_code in _RETRYABLE_STATUS and attempt < self._max_retries:
                        await asyncio.sleep(0.2 * (attempt + 1))
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    return data if isinstance(data, dict) else {"data": data}
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                last_exc = exc
                if attempt < self._max_retries:
                    await asyncio.sleep(0.2 * (attempt + 1))
                    continue
                raise
        assert last_exc is not None
        raise last_exc

    async def guard_input(self, text: str) -> dict[str, Any]:
        return await self._post("critic", "/guard/input", {"text": text})

    async def guard_budget(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._post("critic", "/guard/budget", payload)

    async def search_kb(self, query: str, *, top_k: int = 8) -> dict[str, Any]:
        return await self._post("kb", "/search", {"query": query, "top_k": top_k})

    async def get_niches(self) -> dict[str, Any]:
        return await self._get("analyst", "/niches")

    async def run_debate(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._post("ideation", "/discover/debate", payload, timeout=35.0)

    async def run_challenge(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._post("ideation", "/challenge", payload)

    async def validate_score(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._post("validators", "/validate/score", payload, timeout=660.0)

    async def compute_verdict(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._post("verdict", "/verdict", payload)

    async def simulate_whatif(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._post("verdict", "/whatif", payload)

    async def scout_on_demand(self, *, source: str = "hn", limit: int = 10) -> dict[str, Any]:
        return await self._post("scouts", "/scout", {"source": source, "limit": limit})

    async def record_trace(self, trace: TraceRecord) -> None:
        with contextlib.suppress(Exception):
            await self._post("agentops", "/trace", trace.model_dump(mode="json"), timeout=5.0)
