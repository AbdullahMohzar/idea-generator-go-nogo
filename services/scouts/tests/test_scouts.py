from __future__ import annotations

import json
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from services.scouts.src.client import ToolLayerClient
from services.scouts.src.main import create_app
from shared.schemas.tools import FetchRequest, FetchResponse


class FakeToolLayerTransport:
    def __init__(self) -> None:
        self.called_urls: list[str] = []

    async def fetch(self, request: FetchRequest) -> FetchResponse:
        self.called_urls.append(request.url)
        if "hn.algolia.com" in request.url:
            body = json.dumps(
                {
                    "hits": [
                        {
                            "objectID": "9911",
                            "title": "Show HN: Local CI RAG Evaluator",
                            "url": "https://example.com/rag-ci",
                            "story_text": "Built a fast local evaluator for retrieval.",
                            "created_at": "2026-10-01T10:00:00Z",
                        }
                    ]
                }
            )
        elif "api.github.com" in request.url:
            body = json.dumps(
                {
                    "items": [
                        {
                            "full_name": "acme/sql-drift",
                            "name": "sql-drift",
                            "html_url": "https://github.com/acme/sql-drift",
                            "description": "Detect Postgres schema drift in pull requests",
                            "topics": ["devtools", "postgres"],
                            "stargazers_count": 320,
                            "language": "Python",
                            "created_at": "2026-09-15T12:00:00Z",
                        }
                    ]
                }
            )
        else:
            body = json.dumps(
                [
                    {
                        "name": "ClinicFlow",
                        "slug": "clinicflow",
                        "one_liner": "Automated patient intake forms for small clinics",
                        "long_description": "Eliminates manual paper intake forms.",
                        "batch": "W26",
                        "stage": "seed",
                        "tags": ["healthtech"],
                        "industry": "Healthcare",
                        "launched_at": 1770000000,
                    }
                ]
            )
        return FetchResponse(
            url=request.url,
            source=request.source,
            status_code=200,
            body=body,
            fetched_at=datetime.now(UTC),
        )


def test_scouts_collect_from_all_three_sources_via_tool_layer() -> None:
    transport = FakeToolLayerTransport()
    client = ToolLayerClient(direct_fetcher=transport)
    app = create_app(tool_client=client)

    with TestClient(app) as tc:
        assert tc.get("/health").status_code == 200
        assert tc.get("/ready").status_code == 200

        resp = tc.post("/scout", json={"source": "all", "limit": 1})
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 3
        sources = {c["source"] for c in data["cards"]}
        assert sources == {"hackernews", "github", "yc"}
        assert len(transport.called_urls) >= 3
        assert tc.get("/metrics").status_code == 200
