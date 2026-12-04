from __future__ import annotations

from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from pydantic import BaseModel, Field

from shared.logging import RequestIdMiddleware, configure_logging
from shared.schemas.cards import IdeaCard

from .client import ToolLayerClient
from .connectors import GitHubScout, HackerNewsScout, YCDirectoryScout

logger = configure_logging("scouts")

SCOUT_RUNS = Counter(
    "scouts_collect_total",
    "Total scout collection runs by source",
    ["source"],
)


class ScoutRunRequest(BaseModel):
    source: str = Field(pattern="^(hn|hackernews|github|yc|all)$")
    limit: int = Field(default=50, ge=1, le=600)


class ScoutRunResponse(BaseModel):
    source: str
    count: int
    cards: list[IdeaCard]


def create_app(tool_client: ToolLayerClient | None = None) -> FastAPI:
    application = FastAPI(title="M4 Scout Agents", version="1.0.0")
    application.state.tool_client = tool_client or ToolLayerClient()
    application.add_middleware(RequestIdMiddleware)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "scouts"}

    @application.get("/ready")
    def ready() -> dict[str, str]:
        return {"status": "ready", "tool_layer_url": application.state.tool_client.base_url}

    @application.post("/scout", response_model=ScoutRunResponse)
    async def scout(payload: ScoutRunRequest) -> ScoutRunResponse:
        client: ToolLayerClient = application.state.tool_client
        collected: list[IdeaCard] = []
        try:
            if payload.source in ("hn", "hackernews", "all"):
                collected.extend(await HackerNewsScout(client).collect(limit=payload.limit))
            if payload.source in ("github", "all"):
                collected.extend(await GitHubScout(client).collect(limit=payload.limit))
            if payload.source in ("yc", "all"):
                collected.extend(await YCDirectoryScout(client).collect(limit=payload.limit))
        except Exception as exc:
            logger.warning("Scout failed source=%s error=%s", payload.source, exc)
            raise HTTPException(status_code=502, detail=f"Scout failed: {exc}") from exc

        SCOUT_RUNS.labels(source=payload.source).inc()
        return ScoutRunResponse(source=payload.source, count=len(collected), cards=collected)

    @application.get("/metrics")
    def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return application


app = create_app()
