from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from services.agentops.src.main import create_app as create_agentops_app
from services.agentops.src.store import TraceStore
from services.analyst.src.analyzer import analyze_cards
from services.analyst.src.main import create_app as create_analyst_app
from services.critic.src.main import create_app as create_critic_app
from services.critic.src.verifier import verify_claims
from services.ideation.src.debate import HttpCriticClient
from services.ideation.src.main import create_app as create_ideation_app
from services.kb.src.hybrid import HybridKnowledgeBase
from services.kb.src.main import create_app as create_kb_app
from services.orchestrator.src.clients import DownstreamClients
from services.orchestrator.src.main import create_app as create_orch_app
from services.orchestrator.src.workflows import OrchestratorEngine
from services.scorer.src.rubrics import load_rubrics
from services.scorer.src.scorer import RubricScorerService
from services.validators.src.main import create_app as create_validators_app
from services.validators.src.runners import ScorerClient
from services.verdict.src.main import app as verdict_app
from shared.schemas.cards import IdeaCard
from shared.schemas.profile import ComputeTier, GoalType, StudentProfile


def _seed_cards() -> list[IdeaCard]:
    now = datetime.now(UTC)
    return [
        IdeaCard(
            id="card_s1",
            name="DriftWatch",
            summary="Detect Postgres Alembic migration drift in GitHub pull requests.",
            problem="Manual Postgres migration checks are slow and missing in CI.",
            niche_tags=["devtools", "data-infra"],
            stage="launched",
            source="hackernews",
            url="https://news.ycombinator.com/item?id=1001",
            published_at=date(2026, 9, 10),
            fetched_at=now,
            text="Manual Postgres schema drift checks are slow and broken in CI.",
        ),
        IdeaCard(
            id="card_s2",
            name="AlembicGate",
            summary="Automated SQL schema diff checker for CI pipelines.",
            problem="Teams complain schema mismatches break staging deploys.",
            niche_tags=["devtools"],
            stage="launched",
            source="github",
            url="https://github.com/example/alembicgate",
            published_at=date(2026, 10, 12),
            fetched_at=now,
            text="Automated Alembic SQL schema drift gate for pull requests.",
        ),
        IdeaCard(
            id="card_s3",
            name="SchemaPulse",
            summary="Database migration verification for engineering teams.",
            problem="Hard to catch column drops before deployment.",
            niche_tags=["devtools"],
            stage="seed",
            source="yc",
            url="https://www.ycombinator.com/companies/schemapulse",
            published_at=date(2026, 11, 5),
            fetched_at=now,
            text="Database migration verification for Postgres teams.",
        ),
    ]


def _profile() -> StudentProfile:
    return StudentProfile(
        user_id="u_orch",
        skills=["python", "postgres", "docker"],
        hours_per_week=20,
        weeks_available=12,
        team_size=2,
        compute=ComputeTier.LAPTOP,
        goal=GoalType.PORTFOLIO,
        interests=["devtools"],
    )


def _build_wired_orchestrator(
    tmp_path: Path, *, seed_kb: bool = True
) -> tuple[TestClient, TraceStore]:
    kb = HybridKnowledgeBase()
    cards = _seed_cards()
    if seed_kb:
        kb.ingest_cards(cards)
    kb_app = create_kb_app(kb=kb)
    analyst_app = create_analyst_app(initial_report=analyze_cards(cards))

    async def kb_lookup(eid: str):
        return kb.get_evidence(eid)

    critic_app = create_critic_app(evidence_lookup=kb_lookup)
    ideation_app = create_ideation_app(critic_client=HttpCriticClient(local_checker=verify_claims))
    scorer_svc = RubricScorerService(load_rubrics())
    validators_app = create_validators_app(scorer_client=ScorerClient(local_scorer=scorer_svc))
    trace_store = TraceStore(traces_dir=tmp_path)
    agentops_app = create_agentops_app(store=trace_store)

    clients = DownstreamClients(
        kb_client=httpx.AsyncClient(transport=httpx.ASGITransport(app=kb_app), base_url="http://kb"),
        analyst_client=httpx.AsyncClient(
            transport=httpx.ASGITransport(app=analyst_app), base_url="http://analyst"
        ),
        critic_client=httpx.AsyncClient(
            transport=httpx.ASGITransport(app=critic_app), base_url="http://critic"
        ),
        ideation_client=httpx.AsyncClient(
            transport=httpx.ASGITransport(app=ideation_app), base_url="http://ideation"
        ),
        validators_client=httpx.AsyncClient(
            transport=httpx.ASGITransport(app=validators_app), base_url="http://validators"
        ),
        verdict_client=httpx.AsyncClient(
            transport=httpx.ASGITransport(app=verdict_app), base_url="http://verdict"
        ),
        agentops_client=httpx.AsyncClient(
            transport=httpx.ASGITransport(app=agentops_app), base_url="http://agentops"
        ),
    )
    orch_app = create_orch_app(OrchestratorEngine(clients=clients))
    return TestClient(orch_app), trace_store


def test_validate_clarify_budget_sse_whatif_and_challenge(tmp_path: Path) -> None:
    client, trace_store = _build_wired_orchestrator(tmp_path, seed_kb=True)
    with client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200

        # 1. Brief idea + deep_search -> triggers U5 clarifying question, then U4 approval
        r1 = client.post(
            "/workflows/validate",
            json={
                "idea_id": "idea_ci",
                "idea_title": "Postgres Drift CI",
                "idea_text": "Postgres drift check",
                "profile": _profile().model_dump(mode="json"),
                "deep_search": True,
            },
        )
        assert r1.status_code == 200
        assert r1.json()["status"] == "waiting_for_answer"
        run_id = r1.json()["run_id"]

        # Answer clarifying question -> pauses at U4 budget approval
        r2 = client.post(
            f"/runs/{run_id}/answer",
            json={"answer": "For backend student teams running Alembic migrations in GitHub CI."},
        )
        assert r2.status_code == 200
        assert r2.json()["status"] == "waiting_for_approval"
        assert r2.json()["approval_prompt"]["estimated_cost_usd"] > 0

        # Approve deep search -> completes with verdict card + traces + SSE events
        r3 = client.post(f"/runs/{run_id}/approve", json={"approved": True})
        assert r3.status_code == 200
        data = r3.json()
        assert data["status"] == "completed"
        assert data["verdict"]["verdict"] in ("GO", "PIVOT", "NO-GO")
        assert len(trace_store.read_run(run_id)) >= 5

        sse = client.get(f"/runs/{run_id}/events")
        assert sse.status_code == 200
        assert "data:" in sse.text

        # U7 What-If creates version 2 incrementally
        wif = client.post(
            "/workflows/whatif",
            json={"run_id": run_id, "override_dimension": "competition", "override_score": 4.5},
        )
        assert wif.status_code == 200
        assert wif.json()["simulated_verdict"]["version"] == 2

        # U8 Challenge claim
        ch = client.post(
            "/workflows/challenge",
            json={
                "run_id": run_id,
                "dimension": "demand_pain",
                "claim_to_challenge": "Alien spaceships use Postgres drift",
            },
        )
        assert ch.status_code == 200


def test_discover_ranked_ideas_and_insufficient_evidence(tmp_path: Path) -> None:
    client, _ = _build_wired_orchestrator(tmp_path, seed_kb=True)
    with client:
        disc = client.post(
            "/workflows/discover",
            json={
                "profile": _profile().model_dump(mode="json"),
                "niche_wish": "Postgres migration drift",
                "max_rounds": 2,
                "max_ideas": 2,
            },
        )
        assert disc.status_code == 200
        body = disc.json()
        assert body["status"] == "completed"
        assert len(body["discover_results"]) >= 1
        assert body["discover_results"][0]["verdict"]["verdict"] in (
            "GO",
            "PIVOT",
            "NO-GO",
            "INSUFFICIENT_EVIDENCE",
        )

    # Empty KB -> Validate returns INSUFFICIENT_EVIDENCE (U10, never guesses)
    empty_client, _ = _build_wired_orchestrator(tmp_path / "empty", seed_kb=False)
    with empty_client:
        val = empty_client.post(
            "/workflows/validate",
            json={
                "idea_id": "idea_empty",
                "idea_title": "Obscure Hardware Widget",
                "idea_text": "An obscure hardware widget with zero market evidence in KB.",
                "profile": _profile().model_dump(mode="json"),
            },
        )
        assert val.status_code == 200
        assert val.json()["verdict"]["verdict"] == "INSUFFICIENT_EVIDENCE"
        assert empty_client.get("/metrics").status_code == 200


def test_orchestrator_cache_key_includes_profile_and_rubric_version() -> None:
    from services.orchestrator.src.workflows import OrchestratorEngine

    engine = OrchestratorEngine(rubric_version="r1")
    k1 = engine._cache_key("My Idea: Build a CI bot", profile_version=1)
    k2 = engine._cache_key("My Idea: Build a CI bot", profile_version=2)
    k3 = engine._cache_key("My Idea: Build a CI bot", profile_version=1, rubric_version="r2")
    assert ":pv=1:rv=r1" in k1
    assert k1 != k2
    assert k1 != k3

