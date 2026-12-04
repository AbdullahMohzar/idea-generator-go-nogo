from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.gateway.src.db.models import ProfileModel, UserModel
from shared.schemas.profile import ComputeTier, GoalType, StudentProfile, StudentProfileUpdate


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_user_by_email(self, email: str) -> UserModel | None:
        stmt = select(UserModel).where(UserModel.email == email.lower())
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_user_by_id(self, user_id: str) -> UserModel | None:
        stmt = select(UserModel).where(UserModel.id == user_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_user_with_default_profile(
        self,
        *,
        email: str,
        password_hash: str,
    ) -> tuple[UserModel, ProfileModel]:
        user = UserModel(
            id=f"u_{uuid.uuid4().hex[:12]}",
            email=email.lower(),
            password_hash=password_hash,
        )
        profile = ProfileModel(
            user_id=user.id,
            skills=[],
            hours_per_week=10.0,
            weeks_available=12,
            team_size=1,
            compute=ComputeTier.LAPTOP.value,
            goal=GoalType.PORTFOLIO.value,
            interests=[],
            profile_version=1,
        )
        self._session.add(user)
        await self._session.flush()
        self._session.add(profile)
        await self._session.commit()
        await self._session.refresh(user)
        await self._session.refresh(profile)
        return user, profile

    async def get_profile(self, user_id: str) -> ProfileModel | None:
        stmt = select(ProfileModel).where(ProfileModel.user_id == user_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def upsert_profile(
        self,
        user_id: str,
        patch: StudentProfileUpdate,
    ) -> ProfileModel:
        existing = await self.get_profile(user_id)
        if existing is None:
            profile = ProfileModel(
                user_id=user_id,
                skills=patch.skills if patch.skills is not None else [],
                hours_per_week=patch.hours_per_week if patch.hours_per_week is not None else 10.0,
                weeks_available=patch.weeks_available if patch.weeks_available is not None else 12,
                team_size=patch.team_size if patch.team_size is not None else 1,
                compute=(patch.compute or ComputeTier.LAPTOP).value,
                goal=(patch.goal or GoalType.PORTFOLIO).value,
                interests=patch.interests if patch.interests is not None else [],
                profile_version=1,
            )
            self._session.add(profile)
            await self._session.commit()
            await self._session.refresh(profile)
            return profile

        if patch.skills is not None:
            existing.skills = patch.skills
        if patch.hours_per_week is not None:
            existing.hours_per_week = patch.hours_per_week
        if patch.weeks_available is not None:
            existing.weeks_available = patch.weeks_available
        if patch.team_size is not None:
            existing.team_size = patch.team_size
        if patch.compute is not None:
            existing.compute = patch.compute.value
        if patch.goal is not None:
            existing.goal = patch.goal.value
        if patch.interests is not None:
            existing.interests = patch.interests

        existing.profile_version += 1
        await self._session.commit()
        await self._session.refresh(existing)
        return existing

    @staticmethod
    def to_schema(model: ProfileModel) -> StudentProfile:
        return StudentProfile(
            user_id=model.user_id,
            skills=list(model.skills),
            hours_per_week=model.hours_per_week,
            weeks_available=model.weeks_available,
            team_size=model.team_size,
            compute=ComputeTier(model.compute),
            goal=GoalType(model.goal),
            interests=list(model.interests),
            profile_version=model.profile_version,
        )
