from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from services.gateway.src.deps import (
    AppContainer,
    enforce_rate_limit,
    get_container,
    get_current_user_id,
    get_idea_service,
)
from services.gateway.src.repositories.idea_repo import IdeaRepository
from services.gateway.src.repositories.user_repo import UserRepository
from services.gateway.src.schemas import CreateIdeaRequest
from services.gateway.src.services.idea_service import IdeaService
from services.gateway.src.services.profile_service import ProfileService
from shared.schemas.scoring import DimensionName
from shared.schemas.verdict import VerdictResult

router = APIRouter(tags=["workflows"], dependencies=[Depends(enforce_rate_limit)])


class PublicDiscoverRequest(BaseModel):
    niche_wish: str = ""
    max_rounds: int = Field(default=2, ge=1, le=3)
    max_ideas: int = Field(default=3, ge=1, le=6)


class PublicValidateRequest(BaseModel):
    idea_title: str = Field(min_length=2, max_length=255)
    idea_text: str = Field(min_length=5, max_length=10000)
    deep_search: bool = False
    estimated_hours: float | None = Field(default=None, gt=0.0)


class PublicAnswerRequest(BaseModel):
    answer: str = Field(min_length=5)


class PublicApprovalRequest(BaseModel):
    approved: bool


class PublicChallengeRequest(BaseModel):
    run_id: str
    dimension: DimensionName
    claim_to_challenge: str = Field(min_length=3)


class PublicWhatIfRequest(BaseModel):
    run_id: str
    override_dimension: DimensionName | None = None
    override_score: float | None = Field(default=None, ge=0.0, le=5.0)
    override_estimated_hours: float | None = Field(default=None, gt=0.0)
    clear_risk_blocker: bool = False
    clear_duplicate_product: bool = False


async def _orch_post(
    container: AppContainer,
    path: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    url = f"{container.settings.orchestrator_url.rstrip('/')}{path}"
    try:
        async with httpx.AsyncClient(timeout=720.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code >= 400:
                raise HTTPException(status_code=resp.status_code, detail=resp.text)
            data = resp.json()
            return data if isinstance(data, dict) else {"data": data}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Orchestrator unreachable: {exc}") from exc


async def _proxy_get(base_url: str, path: str) -> Any:
    url = f"{base_url.rstrip('/')}{path}"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url)
            if resp.status_code >= 400:
                raise HTTPException(status_code=resp.status_code, detail=resp.text)
            return resp.json()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Upstream unreachable: {exc}") from exc


@router.post("/discover")
async def discover(
    payload: PublicDiscoverRequest,
    user_id: str = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    async with container.db.session_factory() as session:
        profile_service = ProfileService(
            UserRepository(session), container.cache, container.settings
        )
        profile, _ = await profile_service.get_profile(user_id)
    return await _orch_post(
        container,
        "/workflows/discover",
        {
            "profile": profile.model_dump(mode="json"),
            "niche_wish": payload.niche_wish,
            "max_rounds": payload.max_rounds,
            "max_ideas": payload.max_ideas,
        },
    )


@router.post("/validate")
async def validate(
    payload: PublicValidateRequest,
    user_id: str = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    async with container.db.session_factory() as session:
        user_repo = UserRepository(session)
        profile_service = ProfileService(user_repo, container.cache, container.settings)
        idea_service = IdeaService(
            IdeaRepository(session), user_repo, container.cache, container.settings
        )
        profile, _ = await profile_service.get_profile(user_id)
        created = await idea_service.create_idea(
            user_id,
            CreateIdeaRequest(title=payload.idea_title, text=payload.idea_text, source="own"),
        )
    orch_payload: dict[str, Any] = {
        "idea_id": created.id,
        "idea_title": payload.idea_title,
        "idea_text": payload.idea_text,
        "profile": profile.model_dump(mode="json"),
        "deep_search": payload.deep_search,
    }
    if payload.estimated_hours is not None:
        orch_payload["estimated_hours"] = payload.estimated_hours

    result = await _orch_post(container, "/workflows/validate", orch_payload)
    if result.get("verdict"):
        async with container.db.session_factory() as session:
            idea_service = IdeaService(
                IdeaRepository(session),
                UserRepository(session),
                container.cache,
                container.settings,
            )
            await idea_service.save_verdict_for_version(
                user_id=user_id,
                idea_id=created.id,
                version_num=1,
                verdict=VerdictResult.model_validate(result["verdict"]),
            )
    return result


@router.get("/runs/{run_id}")
async def get_run(
    run_id: str,
    _: str = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container),
) -> Any:
    return await _proxy_get(container.settings.orchestrator_url, f"/runs/{run_id}")


@router.get("/runs/{run_id}/events")
async def stream_run_events(
    run_id: str,
    _: str = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container),
) -> StreamingResponse:
    url = f"{container.settings.orchestrator_url.rstrip('/')}/runs/{run_id}/events"

    async def relay() -> AsyncIterator[bytes]:
        async with (
            httpx.AsyncClient(timeout=30.0) as client,
            client.stream("GET", url) as resp,
        ):
            async for chunk in resp.aiter_bytes():
                yield chunk

    return StreamingResponse(relay(), media_type="text/event-stream")


@router.post("/runs/{run_id}/answer")
async def answer_run(
    run_id: str,
    payload: PublicAnswerRequest,
    user_id: str = Depends(get_current_user_id),
    idea_service: IdeaService = Depends(get_idea_service),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    res = await _orch_post(container, f"/runs/{run_id}/answer", {"answer": payload.answer})
    if res.get("verdict") and res.get("idea_id"):
        await idea_service.save_verdict_for_version(
            user_id=user_id,
            idea_id=str(res["idea_id"]),
            version_num=1,
            verdict=VerdictResult.model_validate(res["verdict"]),
        )
    return res


@router.post("/runs/{run_id}/approve")
async def approve_run(
    run_id: str,
    payload: PublicApprovalRequest,
    user_id: str = Depends(get_current_user_id),
    idea_service: IdeaService = Depends(get_idea_service),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    res = await _orch_post(container, f"/runs/{run_id}/approve", {"approved": payload.approved})
    if res.get("verdict") and res.get("idea_id"):
        await idea_service.save_verdict_for_version(
            user_id=user_id,
            idea_id=str(res["idea_id"]),
            version_num=1,
            verdict=VerdictResult.model_validate(res["verdict"]),
        )
    return res


@router.post("/ideas/{idea_id}/challenge")
async def challenge_idea(
    idea_id: str,
    payload: PublicChallengeRequest,
    user_id: str = Depends(get_current_user_id),
    idea_service: IdeaService = Depends(get_idea_service),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    res = await _orch_post(
        container,
        "/workflows/challenge",
        {
            "run_id": payload.run_id,
            "dimension": payload.dimension.value,
            "claim_to_challenge": payload.claim_to_challenge,
        },
    )
    await idea_service.save_verdict_for_version(
        user_id=user_id,
        idea_id=idea_id,
        version_num=1,
        verdict=VerdictResult.model_validate(res),
    )
    return res


@router.post("/ideas/{idea_id}/whatif")
async def whatif_idea(
    idea_id: str,
    payload: PublicWhatIfRequest,
    user_id: str = Depends(get_current_user_id),
    idea_service: IdeaService = Depends(get_idea_service),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    res = await _orch_post(
        container,
        "/workflows/whatif",
        payload.model_dump(mode="json", exclude_none=True),
    )
    if res.get("simulated_verdict"):
        changes: list[str] = []
        if payload.override_dimension is not None and payload.override_score is not None:
            changes.append(f"{payload.override_dimension.value}={payload.override_score}")
        if payload.override_estimated_hours is not None:
            changes.append(f"hours={payload.override_estimated_hours}")
        if payload.clear_risk_blocker:
            changes.append("cleared risk blocker")
        if payload.clear_duplicate_product:
            changes.append("cleared duplicate product")
        change_desc = ", ".join(changes) if changes else "applied recommended what-if change"

        envelope = await idea_service.add_version_and_save_verdict(
            user_id=user_id,
            idea_id=idea_id,
            text=f"What-if simulation ({change_desc})",
            verdict=VerdictResult.model_validate(res["simulated_verdict"]),
        )
        res["simulated_verdict"] = envelope.verdict.model_dump(mode="json")
    return res


@router.get("/agentops/dashboard")
async def agentops_dashboard(
    _: str = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container),
) -> Any:
    return await _proxy_get(container.settings.agentops_url, "/dashboard")


@router.get("/agentops/runs/{run_id}/trace")
async def agentops_trace(
    run_id: str,
    _: str = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container),
) -> Any:
    return await _proxy_get(container.settings.agentops_url, f"/runs/{run_id}/trace")


@router.get("/agentops/drift")
async def agentops_drift(
    _: str = Depends(get_current_user_id),
    container: AppContainer = Depends(get_container),
) -> Any:
    return await _proxy_get(container.settings.agentops_url, "/drift/latest")
