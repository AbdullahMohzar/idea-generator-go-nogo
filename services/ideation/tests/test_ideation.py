from __future__ import annotations

from fastapi.testclient import TestClient

from services.critic.src.verifier import verify_claims
from services.ideation.src.debate import HttpCriticClient, run_debate
from services.ideation.src.main import create_app
from services.ideation.src.schemas import DebateRequest, SkepticObjection
from shared.schemas.cards import NicheSummary
from shared.schemas.profile import ComputeTier, GoalType, StudentProfile
from shared.schemas.scoring import DimensionName, EvidenceItem


def _profile() -> StudentProfile:
    return StudentProfile(
        user_id="u_1",
        skills=["python", "react", "docker"],
        hours_per_week=15,
        weeks_available=10,
        team_size=1,
        compute=ComputeTier.LAPTOP,
        goal=GoalType.PORTFOLIO,
        interests=["devtools"],
    )


def _evidence() -> list[EvidenceItem]:
    return [
        EvidenceItem(
            evidence_id="card_good#c0",
            card_id="card_good",
            quote=(
                "Developers complain manual Postgres schema drift checks are slow "
                "and missing in CI."
            ),
            source="hackernews",
            url="https://news.ycombinator.com/item?id=101",
        ),
        EvidenceItem(
            evidence_id="card_clone#c0",
            card_id="card_clone",
            quote=(
                "Exact clone of LinkTree already exists as a saturated commodity "
                "with hundreds of clones."
            ),
            source="github",
            url="https://github.com/example/link-clone",
        ),
    ]


async def test_debate_bounded_rounds_and_critic_filters_objections() -> None:
    critic = HttpCriticClient(local_checker=verify_claims)
    req = DebateRequest(
        profile=_profile(),
        niche_wish="devtools",
        niches=[
            NicheSummary(
                id="n_dev",
                name="devtools",
                size=40,
                trend_slope=0.6,
                trend_label="rising",
                top_gaps=["Postgres schema drift"],
                evidence_card_ids=["card_good"],
            )
        ],
        evidence_items=_evidence(),
        max_rounds=3,
        max_ideas=2,
    )

    # Inject one unsupported hallucinated objection on cand_r1_1 (should be discarded by Critic)
    injected = {
        "cand_r1_1": [
            SkepticObjection(
                claim="Hallucinated objection with fake id",
                dimension=DimensionName.COMPETITION,
                evidence_ids=["card_nonexistent#c0"],
                fatal=True,
            )
        ]
    }
    resp = await run_debate(req, critic_client=critic, injected_skeptic_objections=injected)
    assert resp.rounds_run <= 3
    assert resp.round_logs[0].discarded_unsupported_objections == 1
    assert len(resp.survivors) == 1
    assert resp.survivors[0].evidence_ids[0] == "card_good#c0"
    assert len(resp.dropped) == 1
    assert resp.dropped[0].dropped is True


def test_ideation_fastapi_discover_and_challenge() -> None:
    critic = HttpCriticClient(local_checker=verify_claims)
    app = create_app(critic_client=critic)

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200

        deb = client.post(
            "/discover/debate",
            json={
                "profile": _profile().model_dump(mode="json"),
                "niche_wish": "devtools",
                "evidence_items": [e.model_dump(mode="json") for e in _evidence()],
                "max_rounds": 2,
                "max_ideas": 2,
            },
        )
        assert deb.status_code == 200
        body = deb.json()
        assert len(body["survivors"]) == 1
        assert len(body["dropped"]) == 1

        # Challenge supported claim vs unsupported claim
        ch_ok = client.post(
            "/challenge",
            json={
                "idea_title": "LinkClone",
                "idea_text": "Bookmark page",
                "dimension": "differentiation",
                "claim_to_challenge": "Exact clone saturated commodity",
                "evidence_items": [e.model_dump(mode="json") for e in _evidence()],
            },
        )
        assert ch_ok.status_code == 200
        assert ch_ok.json()["defended"] is True

        ch_bad = client.post(
            "/challenge",
            json={
                "idea_title": "CI Checker",
                "idea_text": "Postgres drift",
                "dimension": "competition",
                "claim_to_challenge": "Alien spacecraft competitors dominate Mars",
                "evidence_items": [e.model_dump(mode="json") for e in _evidence()],
            },
        )
        assert ch_bad.status_code == 200
        assert ch_bad.json()["defended"] is False
        assert client.get("/metrics").status_code == 200
