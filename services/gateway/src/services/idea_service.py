from __future__ import annotations

from services.gateway.src.config import GatewaySettings
from services.gateway.src.metrics import GATEWAY_CACHE_EVENTS
from services.gateway.src.providers.cache import CacheProvider, make_verdict_cache_key
from services.gateway.src.repositories.idea_repo import IdeaRepository
from services.gateway.src.repositories.user_repo import UserRepository
from services.gateway.src.schemas import (
    CachedVerdictEnvelope,
    CreateIdeaRequest,
    IdeaComparisonResponse,
    IdeaDimensionComparison,
    IdeaSummary,
    IdeaVersionDetail,
)
from services.gateway.src.services.errors import NotFoundError
from shared.schemas.scoring import ALL_DIMENSIONS
from shared.schemas.verdict import VerdictResult


class IdeaService:
    def __init__(
        self,
        idea_repo: IdeaRepository,
        user_repo: UserRepository,
        cache: CacheProvider,
        settings: GatewaySettings,
    ) -> None:
        self._idea_repo = idea_repo
        self._user_repo = user_repo
        self._cache = cache
        self._settings = settings

    async def create_idea(self, user_id: str, payload: CreateIdeaRequest) -> IdeaSummary:
        idea, version = await self._idea_repo.create_idea_with_version(
            user_id=user_id,
            title=payload.title,
            text=payload.text,
            source=payload.source,
        )
        return IdeaSummary(
            id=idea.id,
            user_id=idea.user_id,
            title=idea.title,
            source=idea.source,
            latest_version=version.version,
            created_at=idea.created_at,
        )

    async def list_ideas(self, user_id: str) -> list[IdeaSummary]:
        ideas = await self._idea_repo.list_ideas_for_user(user_id)
        summaries: list[IdeaSummary] = []
        for idea in ideas:
            latest_ver = await self._idea_repo.get_latest_version(idea.id)
            ver_num = latest_ver.version if latest_ver is not None else 1
            verdict_label: str | None = None
            verdict_score: float | None = None
            if latest_ver is not None:
                v_row = await self._idea_repo.get_latest_verdict_for_version(
                    version_id=latest_ver.id
                )
                if v_row is not None:
                    verdict_label = v_row.verdict
                    verdict_score = v_row.score
            summaries.append(
                IdeaSummary(
                    id=idea.id,
                    user_id=idea.user_id,
                    title=idea.title,
                    source=idea.source,
                    latest_version=ver_num,
                    latest_verdict=verdict_label,
                    latest_score=verdict_score,
                    created_at=idea.created_at,
                )
            )
        return summaries

    async def list_versions(self, *, user_id: str, idea_id: str) -> list[IdeaVersionDetail]:
        idea = await self._idea_repo.get_idea_for_user(idea_id=idea_id, user_id=user_id)
        if idea is None:
            raise NotFoundError(f"Idea '{idea_id}' not found.")
        versions = await self._idea_repo.list_versions(idea.id)
        return [
            IdeaVersionDetail(
                id=v.id,
                idea_id=v.idea_id,
                version=v.version,
                text=v.text,
                text_hash=v.text_hash,
                created_at=v.created_at,
            )
            for v in versions
        ]

    async def save_verdict_for_version(
        self,
        *,
        user_id: str,
        idea_id: str,
        version_num: int,
        verdict: VerdictResult,
    ) -> CachedVerdictEnvelope:
        idea = await self._idea_repo.get_idea_for_user(idea_id=idea_id, user_id=user_id)
        if idea is None:
            raise NotFoundError(f"Idea '{idea_id}' not found.")

        version = await self._idea_repo.get_version(idea_id=idea_id, version_num=version_num)
        if version is None:
            raise NotFoundError(f"Idea '{idea_id}' version {version_num} not found.")

        profile = await self._user_repo.get_profile(user_id)
        profile_version = profile.profile_version if profile is not None else 1

        await self._idea_repo.save_verdict(
            version_id=version.id,
            profile_version=profile_version,
            verdict=verdict,
        )
        cache_key = make_verdict_cache_key(
            idea_hash=version.text_hash,
            profile_version=profile_version,
            rubric_version=verdict.versions.rubrics,
            engine_version=verdict.versions.engine,
        )
        return CachedVerdictEnvelope(cache_hit=False, cache_key=cache_key, verdict=verdict)

    async def add_version_and_save_verdict(
        self,
        *,
        user_id: str,
        idea_id: str,
        text: str,
        verdict: VerdictResult,
    ) -> CachedVerdictEnvelope:
        idea = await self._idea_repo.get_idea_for_user(idea_id=idea_id, user_id=user_id)
        if idea is None:
            raise NotFoundError(f"Idea '{idea_id}' not found.")

        new_ver = await self._idea_repo.add_idea_version(idea_id=idea_id, text=text)
        updated_verdict = verdict.model_copy(update={"version": new_ver.version})
        profile = await self._user_repo.get_profile(user_id)
        profile_version = profile.profile_version if profile is not None else 1

        await self._idea_repo.save_verdict(
            version_id=new_ver.id,
            profile_version=profile_version,
            verdict=updated_verdict,
        )
        cache_key = make_verdict_cache_key(
            idea_hash=new_ver.text_hash,
            profile_version=profile_version,
            rubric_version=updated_verdict.versions.rubrics,
            engine_version=updated_verdict.versions.engine,
        )
        return CachedVerdictEnvelope(cache_hit=False, cache_key=cache_key, verdict=updated_verdict)

    async def get_cached_or_db_verdict(
        self,
        *,
        user_id: str,
        idea_id: str,
        version_num: int | None = None,
    ) -> CachedVerdictEnvelope:
        idea = await self._idea_repo.get_idea_for_user(idea_id=idea_id, user_id=user_id)
        if idea is None:
            raise NotFoundError(f"Idea '{idea_id}' not found.")

        version = (
            await self._idea_repo.get_version(idea_id=idea_id, version_num=version_num)
            if version_num is not None
            else await self._idea_repo.get_latest_version(idea_id)
        )
        if version is None:
            raise NotFoundError(f"Version not found for idea '{idea_id}'.")

        profile = await self._user_repo.get_profile(user_id)
        profile_version = profile.profile_version if profile is not None else 1

        cache_key = make_verdict_cache_key(
            idea_hash=version.text_hash,
            profile_version=profile_version,
            rubric_version=self._settings.rubric_version,
            engine_version=self._settings.engine_version,
        )
        cached = await self._cache.get_json(cache_key)
        if cached is not None:
            GATEWAY_CACHE_EVENTS.labels(kind="verdict", outcome="hit").inc()
            return CachedVerdictEnvelope(
                cache_hit=True,
                cache_key=cache_key,
                verdict=VerdictResult.model_validate(cached),
            )

        verdict_row = await self._idea_repo.get_latest_verdict_for_version(
            version_id=version.id,
            profile_version=profile_version,
            rubric_version=self._settings.rubric_version,
            engine_version=self._settings.engine_version,
        )
        if verdict_row is None:
            raise NotFoundError(
                f"No verdict for idea '{idea_id}' matching profile v{profile_version} "
                f"and rubric {self._settings.rubric_version}."
            )

        GATEWAY_CACHE_EVENTS.labels(kind="verdict", outcome="miss").inc()
        verdict_obj = VerdictResult.model_validate(verdict_row.payload)
        await self._cache.set_json(
            cache_key,
            verdict_obj.model_dump(mode="json"),
            self._settings.cache_ttl_seconds,
        )
        return CachedVerdictEnvelope(
            cache_hit=False,
            cache_key=cache_key,
            verdict=verdict_obj,
        )

    async def compare_ideas(
        self,
        *,
        user_id: str,
        idea_a_id: str,
        idea_b_id: str,
    ) -> IdeaComparisonResponse:
        idea_a = await self._idea_repo.get_idea_for_user(idea_id=idea_a_id, user_id=user_id)
        if idea_a is None:
            raise NotFoundError(f"Idea '{idea_a_id}' not found.")
        idea_b = await self._idea_repo.get_idea_for_user(idea_id=idea_b_id, user_id=user_id)
        if idea_b is None:
            raise NotFoundError(f"Idea '{idea_b_id}' not found.")

        ver_a = await self._idea_repo.get_latest_version(idea_a.id)
        ver_b = await self._idea_repo.get_latest_version(idea_b.id)
        v_a = (
            await self._idea_repo.get_latest_verdict_for_version(version_id=ver_a.id)
            if ver_a is not None
            else None
        )
        v_b = (
            await self._idea_repo.get_latest_verdict_for_version(version_id=ver_b.id)
            if ver_b is not None
            else None
        )

        scores_a: dict[str, float] = {}
        if v_a is not None:
            parsed_a = VerdictResult.model_validate(v_a.payload)
            scores_a = {s.dimension.value: s.score for s in parsed_a.scores}

        scores_b: dict[str, float] = {}
        if v_b is not None:
            parsed_b = VerdictResult.model_validate(v_b.payload)
            scores_b = {s.dimension.value: s.score for s in parsed_b.scores}

        dimensions: list[IdeaDimensionComparison] = []
        for dim in ALL_DIMENSIONS:
            sa = scores_a.get(dim.value)
            sb = scores_b.get(dim.value)
            delta = round(sa - sb, 2) if (sa is not None and sb is not None) else None
            dimensions.append(
                IdeaDimensionComparison(
                    dimension=dim,
                    idea_a_score=sa,
                    idea_b_score=sb,
                    delta=delta,
                )
            )

        return IdeaComparisonResponse(
            idea_a_id=idea_a.id,
            idea_a_title=idea_a.title,
            idea_a_verdict=v_a.verdict if v_a is not None else None,
            idea_a_score=v_a.score if v_a is not None else None,
            idea_b_id=idea_b.id,
            idea_b_title=idea_b.title,
            idea_b_verdict=v_b.verdict if v_b is not None else None,
            idea_b_score=v_b.score if v_b is not None else None,
            dimensions=dimensions,
        )
