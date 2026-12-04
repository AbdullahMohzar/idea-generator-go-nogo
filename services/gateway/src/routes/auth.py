from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from services.gateway.src.deps import enforce_rate_limit, get_auth_service
from services.gateway.src.schemas import AuthResponse, LoginRequest, RegisterRequest
from services.gateway.src.services.auth_service import AuthService
from services.gateway.src.services.errors import ConflictError, UnauthorizedError

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(enforce_rate_limit)])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthResponse:
    try:
        return await auth_service.register(email=payload.email, password=payload.password)
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthResponse:
    try:
        return await auth_service.login(email=payload.email, password=payload.password)
    except UnauthorizedError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
