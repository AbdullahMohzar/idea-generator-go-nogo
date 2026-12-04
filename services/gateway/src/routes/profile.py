from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status

from services.gateway.src.deps import enforce_rate_limit, get_current_user_id, get_profile_service
from services.gateway.src.services.errors import NotFoundError
from services.gateway.src.services.profile_service import ProfileService
from shared.schemas.profile import StudentProfile, StudentProfileUpdate

router = APIRouter(tags=["profile"], dependencies=[Depends(enforce_rate_limit)])


@router.get("/profile", response_model=StudentProfile)
async def get_profile(
    response: Response,
    user_id: str = Depends(get_current_user_id),
    profile_service: ProfileService = Depends(get_profile_service),
) -> StudentProfile:
    try:
        profile, cache_hit = await profile_service.get_profile(user_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    response.headers["X-Cache"] = "HIT" if cache_hit else "MISS"
    return profile


@router.put("/profile", response_model=StudentProfile)
async def update_profile(
    payload: StudentProfileUpdate,
    user_id: str = Depends(get_current_user_id),
    profile_service: ProfileService = Depends(get_profile_service),
) -> StudentProfile:
    return await profile_service.update_profile(user_id, payload)
