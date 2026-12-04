from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from services.gateway.src.deps import enforce_rate_limit, get_current_user_id, get_idea_service
from services.gateway.src.schemas import (
    CachedVerdictEnvelope,
    CreateIdeaRequest,
    IdeaComparisonResponse,
    IdeaSummary,
    IdeaVersionDetail,
    SaveVerdictRequest,
)
from services.gateway.src.services.errors import NotFoundError
from services.gateway.src.services.idea_service import IdeaService

router = APIRouter(tags=["ideas"], dependencies=[Depends(enforce_rate_limit)])


@router.post("/ideas", response_model=IdeaSummary, status_code=status.HTTP_201_CREATED)
async def create_idea(
    payload: CreateIdeaRequest,
    user_id: str = Depends(get_current_user_id),
    idea_service: IdeaService = Depends(get_idea_service),
) -> IdeaSummary:
    return await idea_service.create_idea(user_id, payload)


@router.get("/ideas", response_model=list[IdeaSummary])
async def list_ideas(
    user_id: str = Depends(get_current_user_id),
    idea_service: IdeaService = Depends(get_idea_service),
) -> list[IdeaSummary]:
    return await idea_service.list_ideas(user_id)


@router.get("/ideas/{idea_id}/versions", response_model=list[IdeaVersionDetail])
async def list_idea_versions(
    idea_id: str,
    user_id: str = Depends(get_current_user_id),
    idea_service: IdeaService = Depends(get_idea_service),
) -> list[IdeaVersionDetail]:
    try:
        return await idea_service.list_versions(user_id=user_id, idea_id=idea_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/ideas/{idea_id}/verdicts", response_model=CachedVerdictEnvelope)
async def save_idea_verdict(
    idea_id: str,
    payload: SaveVerdictRequest,
    user_id: str = Depends(get_current_user_id),
    idea_service: IdeaService = Depends(get_idea_service),
) -> CachedVerdictEnvelope:
    try:
        return await idea_service.save_verdict_for_version(
            user_id=user_id,
            idea_id=idea_id,
            version_num=payload.version,
            verdict=payload.verdict,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/ideas/{idea_id}/verdict", response_model=CachedVerdictEnvelope)
async def get_idea_verdict(
    idea_id: str,
    response: Response,
    version: int | None = Query(default=None, ge=1),
    user_id: str = Depends(get_current_user_id),
    idea_service: IdeaService = Depends(get_idea_service),
) -> CachedVerdictEnvelope:
    try:
        envelope = await idea_service.get_cached_or_db_verdict(
            user_id=user_id,
            idea_id=idea_id,
            version_num=version,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    response.headers["X-Cache"] = "HIT" if envelope.cache_hit else "MISS"
    response.headers["X-Cache-Key"] = envelope.cache_key
    return envelope


@router.get("/compare", response_model=IdeaComparisonResponse)
async def compare_ideas(
    idea_a: str = Query(..., min_length=1),
    idea_b: str = Query(..., min_length=1),
    user_id: str = Depends(get_current_user_id),
    idea_service: IdeaService = Depends(get_idea_service),
) -> IdeaComparisonResponse:
    try:
        return await idea_service.compare_ideas(
            user_id=user_id,
            idea_a_id=idea_a,
            idea_b_id=idea_b,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
