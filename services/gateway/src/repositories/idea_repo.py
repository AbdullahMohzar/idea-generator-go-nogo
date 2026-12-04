from __future__ import annotations

import hashlib
import uuid

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.gateway.src.db.models import (
    DimensionScoreModel,
    IdeaModel,
    IdeaVersionModel,
    VerdictModel,
)
from shared.schemas.verdict import VerdictResult


def compute_text_hash(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:16]


class IdeaRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_idea_with_version(
        self,
        *,
        user_id: str,
        title: str,
        text: str,
        source: str = "own",
    ) -> tuple[IdeaModel, IdeaVersionModel]:
        idea = IdeaModel(
            id=f"idea_{uuid.uuid4().hex[:12]}",
            user_id=user_id,
            title=title,
            source=source,
        )
        version = IdeaVersionModel(
            id=f"ver_{uuid.uuid4().hex[:12]}",
            idea_id=idea.id,
            version=1,
            text=text,
            text_hash=compute_text_hash(text),
        )
        self._session.add(idea)
        await self._session.flush()
        self._session.add(version)
        await self._session.commit()
        await self._session.refresh(idea)
        await self._session.refresh(version)
        return idea, version

    async def add_idea_version(self, *, idea_id: str, text: str) -> IdeaVersionModel:
        versions = await self.list_versions(idea_id)
        next_ver = (versions[-1].version + 1) if versions else 1
        version = IdeaVersionModel(
            id=f"ver_{uuid.uuid4().hex[:12]}",
            idea_id=idea_id,
            version=next_ver,
            text=text,
            text_hash=compute_text_hash(text),
        )
        self._session.add(version)
        await self._session.commit()
        await self._session.refresh(version)
        return version

    async def get_idea_for_user(self, *, idea_id: str, user_id: str) -> IdeaModel | None:
        stmt = select(IdeaModel).where(IdeaModel.id == idea_id, IdeaModel.user_id == user_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_ideas_for_user(self, user_id: str) -> list[IdeaModel]:
        stmt = (
            select(IdeaModel)
            .where(IdeaModel.user_id == user_id)
            .order_by(desc(IdeaModel.created_at))
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_versions(self, idea_id: str) -> list[IdeaVersionModel]:
        stmt = (
            select(IdeaVersionModel)
            .where(IdeaVersionModel.idea_id == idea_id)
            .order_by(IdeaVersionModel.version.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_version(self, *, idea_id: str, version_num: int) -> IdeaVersionModel | None:
        stmt = select(IdeaVersionModel).where(
            IdeaVersionModel.idea_id == idea_id,
            IdeaVersionModel.version == version_num,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_latest_version(self, idea_id: str) -> IdeaVersionModel | None:
        stmt = (
            select(IdeaVersionModel)
            .where(IdeaVersionModel.idea_id == idea_id)
            .order_by(desc(IdeaVersionModel.version))
            .limit(1)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def save_verdict(
        self,
        *,
        version_id: str,
        profile_version: int,
        verdict: VerdictResult,
    ) -> VerdictModel:
        verdict_row = VerdictModel(
            id=f"vrd_{uuid.uuid4().hex[:12]}",
            version_id=version_id,
            run_id=verdict.run_id,
            verdict=verdict.verdict.value,
            stability=verdict.stability.value,
            score=verdict.score,
            confidence=verdict.confidence,
            profile_version=profile_version,
            rubric_version=verdict.versions.rubrics,
            engine_version=verdict.versions.engine,
            payload=verdict.model_dump(mode="json"),
        )
        self._session.add(verdict_row)
        await self._session.flush()
        for dim_score in verdict.scores:
            self._session.add(
                DimensionScoreModel(
                    id=f"ds_{uuid.uuid4().hex[:12]}",
                    verdict_id=verdict_row.id,
                    dimension=dim_score.dimension.value,
                    score=dim_score.score,
                    confidence=dim_score.confidence,
                    evidence_ids=list(dim_score.evidence_ids),
                    reason=dim_score.reason,
                )
            )
        await self._session.commit()
        await self._session.refresh(verdict_row)
        return verdict_row

    async def get_latest_verdict_for_version(
        self,
        *,
        version_id: str,
        profile_version: int | None = None,
        rubric_version: str | None = None,
        engine_version: str | None = None,
    ) -> VerdictModel | None:
        stmt = select(VerdictModel).where(VerdictModel.version_id == version_id)
        if profile_version is not None:
            stmt = stmt.where(VerdictModel.profile_version == profile_version)
        if rubric_version is not None:
            stmt = stmt.where(VerdictModel.rubric_version == rubric_version)
        if engine_version is not None:
            stmt = stmt.where(VerdictModel.engine_version == engine_version)
        stmt = stmt.order_by(desc(VerdictModel.created_at)).limit(1)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()
