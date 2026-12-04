"""M6i Scheduled Ingestion Job: fetches from M4 Scouts and upserts idempotently into M6 KB."""

from __future__ import annotations

import asyncio
import os

import httpx


async def run_ingestion_cycle() -> dict[str, object]:
    scouts_url = os.getenv("SCOUTS_URL", "http://scouts:8000").rstrip("/")
    kb_url = os.getenv("KB_URL", "http://kb:8000").rstrip("/")
    limit = int(os.getenv("INGEST_LIMIT_PER_SOURCE", "150"))

    async with httpx.AsyncClient(timeout=60.0) as client:
        scout_resp = await client.post(
            f"{scouts_url}/scout",
            json={"source": "all", "limit": limit},
        )
        scout_resp.raise_for_status()
        cards = scout_resp.json().get("cards", [])

        ingest_resp = await client.post(
            f"{kb_url}/ingest",
            json={"cards": cards},
        )
        ingest_resp.raise_for_status()
        result: dict[str, object] = ingest_resp.json()
        print(f"Ingestion complete: {result}")
        return result


def main() -> None:
    asyncio.run(run_ingestion_cycle())


if __name__ == "__main__":
    main()
