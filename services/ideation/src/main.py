from __future__ import annotations

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

from shared.llm import GeminiGroqClient, LLMProvider
from shared.logging import RequestIdMiddleware, configure_logging

from .debate import HttpCriticClient, run_challenge, run_debate
from .schemas import ChallengeRequest, ChallengeResponse, DebateRequest, DebateResponse

logger = configure_logging("ideation")

DEBATE_COUNTER = Counter("ideation_debates_total", "Total M8 Discover debate runs")
CHALLENGE_COUNTER = Counter("ideation_challenges_total", "Total M8 Validate challenge checks")


def create_app(
    *,
    critic_client: HttpCriticClient | None = None,
    llm_provider: LLMProvider | None = None,
) -> FastAPI:
    active_critic = critic_client or HttpCriticClient()
    active_llm = llm_provider or GeminiGroqClient()

    application = FastAPI(title="M8 Idea Generator Agents", version="1.0.0")
    application.state.critic_client = active_critic
    application.state.llm_provider = active_llm
    application.add_middleware(RequestIdMiddleware)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "ideation"}

    @application.get("/ready")
    def ready() -> dict[str, str]:
        return {"status": "ready"}

    @application.post("/discover/debate", response_model=DebateResponse)
    async def discover_debate(payload: DebateRequest) -> DebateResponse:
        DEBATE_COUNTER.inc()
        llm_to_use: LLMProvider | None = (
            application.state.llm_provider
            if getattr(application.state.llm_provider, "gemini_api_key", "")
            or getattr(application.state.llm_provider, "groq_api_key", "")
            else None
        )
        return await run_debate(
            payload,
            critic_client=application.state.critic_client,
            llm=llm_to_use,
        )

    @application.post("/challenge", response_model=ChallengeResponse)
    async def challenge(payload: ChallengeRequest) -> ChallengeResponse:
        CHALLENGE_COUNTER.inc()
        return await run_challenge(payload, critic_client=application.state.critic_client)

    @application.get("/metrics")
    def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return application


app = create_app()
