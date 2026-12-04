from __future__ import annotations

from fastapi.testclient import TestClient

from services.scorer.src.rubrics import load_rubrics
from services.scorer.src.scorer import RubricScorerService
from services.validators.src.main import create_app
from services.validators.src.runners import ScorerClient
from shared.schemas.profile import ComputeTier, GoalType, StudentProfile
from shared.schemas.scoring import ALL_DIMENSIONS, DimensionName, EvidenceItem


def _profile() -> StudentProfile:
    return StudentProfile(
        user_id="u_val",
        skills=["python", "postgres", "docker"],
        hours_per_week=15,
        weeks_available=12,
        team_size=2,
        compute=ComputeTier.LAPTOP,
        goal=GoalType.PORTFOLIO,
        interests=["devtools"],
    )


def _evidence() -> list[EvidenceItem]:
    return [
        EvidenceItem(
            evidence_id="card_1#c0",
            card_id="card_1",
            quote="Manual Postgres schema drift checks are slow and broken in CI.",
            source="hackernews",
            url="https://news.ycombinator.com/item?id=1",
        ),
        EvidenceItem(
            evidence_id="card_2#c0",
            card_id="card_2",
            quote="Teams want automated Alembic migration checks in GitHub pull requests.",
            source="github",
            url="https://github.com/acme/drift",
        ),
        EvidenceItem(
            evidence_id="card_3#c0",
            card_id="card_3",
            quote="Database CI verification tools save hours for backend teams.",
            source="yc",
            url="https://www.ycombinator.com/companies/drift",
        ),
    ]


def test_parallel_validators_produce_all_six_scores_and_gates() -> None:
    scorer_svc = RubricScorerService(load_rubrics())
    app = create_app(scorer_client=ScorerClient(local_scorer=scorer_svc))

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200

        resp = client.post(
            "/validate/score",
            json={
                "idea_title": "Postgres Schema Drift Gate",
                "idea_text": (
                    "Automated Postgres Alembic migration drift checker in GitHub Actions CI."
                ),
                "profile": _profile().model_dump(mode="json"),
                "evidence_items": [e.model_dump(mode="json") for e in _evidence()],
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        dims = {s["dimension"] for s in data["scores"]}
        assert dims == {d.value for d in ALL_DIMENSIONS}
        assert data["gate_inputs"]["n_sources"] == 3
        assert data["gate_inputs"]["n_platforms"] == 3
        assert data["gate_inputs"]["risk_blocker"] is None


def test_parallel_validators_risk_and_abstention() -> None:
    scorer_svc = RubricScorerService(load_rubrics())
    app = create_app(scorer_client=ScorerClient(local_scorer=scorer_svc))

    with TestClient(app) as client:
        ev_json = [e.model_dump(mode="json") for e in _evidence()]
        risk_resp = client.post(
            "/validate/score",
            json={
                "idea_title": "Auto LinkedIn Scraper",
                "idea_text": "Tool to scrape LinkedIn profiles automatically.",
                "profile": _profile().model_dump(mode="json"),
                "evidence_items": ev_json,
            },
        )
        assert risk_resp.status_code == 200
        assert risk_resp.json()["gate_inputs"]["risk_blocker"] is not None

        # Empty evidence -> evidence-required dimensions abstain with confidence 0
        empty_resp = client.post(
            "/validate/score",
            json={
                "idea_title": "Unknown Niche Tool",
                "idea_text": "Some obscure tool with zero KB cards retrieved.",
                "profile": _profile().model_dump(mode="json"),
                "evidence_items": [],
            },
        )
        assert empty_resp.status_code == 200
        by_dim = {s["dimension"]: s for s in empty_resp.json()["scores"]}
        assert by_dim[DimensionName.DEMAND_PAIN.value]["confidence"] == 0.0
        assert client.get("/metrics").status_code == 200
