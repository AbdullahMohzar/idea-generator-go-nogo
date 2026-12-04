from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

from shared.logging import RequestIdMiddleware, configure_logging
from shared.schemas.critic import CriticCheckRequest, CriticCheckResponse

from .config import BudgetsConfig, load_budgets_config
from .guardrails import (
    BudgetGuardRequest,
    BudgetGuardResult,
    InputGuardRequest,
    InputGuardResult,
    check_input_rail,
    evaluate_budget,
)
from .verifier import EvidenceLookup, verify_claims

logger = configure_logging("critic")

CRITIC_CHECKS = Counter("critic_checks_total", "Total M12 /check calls")
CRITIC_REJECTED_CLAIMS = Counter(
    "critic_rejected_claims_total",
    "Total unsupported claims rejected by M12 Critic",
)
CRITIC_BLOCKED_INPUTS = Counter(
    "critic_blocked_inputs_total",
    "Total inputs blocked by M12 input guardrail",
)
CRITIC_BUDGET_DECISIONS = Counter(
    "critic_budget_decisions_total",
    "Budget guardrail decisions",
    ["action"],
)


def create_app(
    budgets_config: BudgetsConfig | None = None,
    *,
    evidence_lookup: EvidenceLookup | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        if application.state.budgets is None:
            application.state.budgets = load_budgets_config()
        logger.info("M12 Critic & Guardrails started")
        yield

    application = FastAPI(title="M12 Critic & Guardrails", version="1.0.0", lifespan=lifespan)
    application.state.budgets = budgets_config or load_budgets_config()
    application.state.evidence_lookup = evidence_lookup
    application.add_middleware(RequestIdMiddleware)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "critic"}

    @application.get("/ready")
    def ready() -> dict[str, object]:
        cfg: BudgetsConfig = application.state.budgets
        return {
            "status": "ready",
            "max_cost_usd": cfg.run_caps.max_cost_usd,
            "max_debate_rounds": cfg.run_caps.max_debate_rounds,
        }

    @application.post("/check", response_model=CriticCheckResponse)
    async def check_claims(payload: CriticCheckRequest) -> CriticCheckResponse:
        CRITIC_CHECKS.inc()
        resp = await verify_claims(payload, evidence_lookup=application.state.evidence_lookup)
        rejected = sum(1 for r in resp.results if not r.supported)
        if rejected:
            CRITIC_REJECTED_CLAIMS.inc(rejected)
        return resp

    @application.post("/guard/input", response_model=InputGuardResult)
    def guard_input(payload: InputGuardRequest) -> InputGuardResult:
        res = check_input_rail(payload.text)
        if not res.allowed:
            CRITIC_BLOCKED_INPUTS.inc()
            logger.warning("Input blocked by M12 rail flags=%s", res.flags)
        return res

    @application.post("/guard/budget", response_model=BudgetGuardResult)
    def guard_budget(payload: BudgetGuardRequest) -> BudgetGuardResult:
        cfg: BudgetsConfig = application.state.budgets
        res = evaluate_budget(payload, cfg.run_caps)
        CRITIC_BUDGET_DECISIONS.labels(action=res.action).inc()
        return res

    @application.get("/metrics")
    def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return application


app = create_app()
