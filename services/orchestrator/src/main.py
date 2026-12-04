from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

from shared.logging import RequestIdMiddleware, configure_logging
from shared.schemas.verdict import VerdictResult, WhatIfResponse

from .schemas import (
    AnswerRequest,
    ApprovalRequest,
    DiscoverWorkflowRequest,
    OrchestratorChallengeRequest,
    OrchestratorWhatIfRequest,
    RunState,
    ValidateWorkflowRequest,
)
from .workflows import OrchestratorEngine

logger = configure_logging("orchestrator")

WORKFLOW_COUNTER = Counter(
    "orchestrator_workflows_total",
    "Total workflows started by M3 Orchestrator",
    ["workflow", "status"],
)


def create_app(engine: OrchestratorEngine | None = None) -> FastAPI:
    active_engine = engine or OrchestratorEngine()

    application = FastAPI(title="M3 Orchestrator", version="1.0.0")
    application.state.engine = active_engine
    application.add_middleware(RequestIdMiddleware)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "orchestrator"}

    @application.get("/ready")
    def ready() -> dict[str, str]:
        return {"status": "ready"}

    @application.post("/workflows/discover", response_model=RunState)
    async def discover(payload: DiscoverWorkflowRequest) -> RunState:
        state = await active_engine.start_discover(payload)
        WORKFLOW_COUNTER.labels(workflow="discover", status=state.status.value).inc()
        return state

    @application.post("/workflows/validate", response_model=RunState)
    async def validate(payload: ValidateWorkflowRequest) -> RunState:
        state = await active_engine.start_validate(payload)
        WORKFLOW_COUNTER.labels(workflow="validate", status=state.status.value).inc()
        return state

    @application.get("/runs/{run_id}", response_model=RunState)
    def get_run(run_id: str) -> RunState:
        state = active_engine.get_run(run_id)
        if state is None:
            raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
        return state

    @application.get("/runs/{run_id}/events")
    async def stream_events(run_id: str) -> StreamingResponse:
        state = active_engine.get_run(run_id)
        if state is None:
            raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")

        async def event_generator() -> AsyncIterator[str]:
            events = active_engine.get_events(run_id)
            for ev in events:
                yield f"data: {json.dumps(ev.model_dump(mode='json'))}\n\n"

        return StreamingResponse(event_generator(), media_type="text/event-stream")

    @application.post("/runs/{run_id}/answer", response_model=RunState)
    async def answer(run_id: str, payload: AnswerRequest) -> RunState:
        try:
            return await active_engine.submit_answer(run_id, payload.answer)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/runs/{run_id}/approve", response_model=RunState)
    async def approve(run_id: str, payload: ApprovalRequest) -> RunState:
        try:
            return await active_engine.submit_approval(run_id, payload.approved)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/workflows/challenge", response_model=VerdictResult)
    async def challenge(payload: OrchestratorChallengeRequest) -> VerdictResult:
        try:
            return await active_engine.run_challenge(payload)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/workflows/whatif", response_model=WhatIfResponse)
    async def whatif(payload: OrchestratorWhatIfRequest) -> WhatIfResponse:
        try:
            return await active_engine.run_whatif(payload)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.get("/metrics")
    def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return application


app = create_app()
