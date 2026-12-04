from __future__ import annotations

from services.gateway.src.config import GatewaySettings
from services.gateway.src.providers.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from services.gateway.src.repositories.user_repo import UserRepository
from services.gateway.src.schemas import AuthResponse, UserOut
from services.gateway.src.services.errors import ConflictError, UnauthorizedError


class AuthService:
    def __init__(self, user_repo: UserRepository, settings: GatewaySettings) -> None:
        self._user_repo = user_repo
        self._settings = settings

    async def register(self, *, email: str, password: str) -> AuthResponse:
        existing = await self._user_repo.get_user_by_email(email)
        if existing is not None:
            raise ConflictError("An account with this email already exists.")

        pw_hash = hash_password(password)
        user, profile = await self._user_repo.create_user_with_default_profile(
            email=email,
            password_hash=pw_hash,
        )
        token = create_access_token(
            subject=user.id,
            secret=self._settings.jwt_secret,
            algorithm=self._settings.jwt_algorithm,
            expire_minutes=self._settings.jwt_expire_minutes,
        )
        return AuthResponse(
            access_token=token,
            user=UserOut(id=user.id, email=user.email, created_at=user.created_at),
            profile=self._user_repo.to_schema(profile),
        )

    async def login(self, *, email: str, password: str) -> AuthResponse:
        user = await self._user_repo.get_user_by_email(email)
        if user is None or not verify_password(password, user.password_hash):
            raise UnauthorizedError("Invalid email or password.")

        profile_model = await self._user_repo.get_profile(user.id)
        if profile_model is None:
            raise UnauthorizedError("User profile is missing.")

        token = create_access_token(
            subject=user.id,
            secret=self._settings.jwt_secret,
            algorithm=self._settings.jwt_algorithm,
            expire_minutes=self._settings.jwt_expire_minutes,
        )
        return AuthResponse(
            access_token=token,
            user=UserOut(id=user.id, email=user.email, created_at=user.created_at),
            profile=self._user_repo.to_schema(profile_model),
        )
