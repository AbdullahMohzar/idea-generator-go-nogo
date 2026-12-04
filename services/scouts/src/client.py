from __future__ import annotations

import json
import os
from typing import Protocol

import httpx

from shared.schemas.tools import FetchRequest, FetchResponse


class FetchTransport(Protocol):
    async def fetch(self, request: FetchRequest) -> FetchResponse:
        ...


class ToolLayerClient:
    """Routes 100% of scout HTTP requests through M5 POST /fetch (never direct internet)."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        http_client: httpx.AsyncClient | None = None,
        direct_fetcher: FetchTransport | None = None,
    ) -> None:
        resolved_url = base_url or os.getenv("TOOL_LAYER_URL") or "http://tool-layer:8000"
        self.base_url = resolved_url.rstrip("/")
        self._http_client = http_client
        self._direct_fetcher = direct_fetcher

    async def fetch_json(self, *, url: str, source: str, use_cache: bool = True) -> object:
        req = FetchRequest(url=url, source=source, use_cache=use_cache)
        if self._direct_fetcher is not None:
            resp = await self._direct_fetcher.fetch(req)
            return json.loads(resp.body)

        if self._http_client is not None:
            r = await self._http_client.post(f"{self.base_url}/fetch", json=req.model_dump())
            r.raise_for_status()
            parsed = FetchResponse.model_validate(r.json())
            return json.loads(parsed.body)

        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.post(f"{self.base_url}/fetch", json=req.model_dump())
            r.raise_for_status()
            parsed = FetchResponse.model_validate(r.json())
            return json.loads(parsed.body)
