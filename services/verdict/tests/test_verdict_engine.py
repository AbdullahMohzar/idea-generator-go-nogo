from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from services.verdict.src.config import load_verdict_config
from services.verdict.src.engine import compute_verdict, simulate_what_if
from services.verdict.src.main import app
from shared.schemas.profile import ComputeTier, GoalType, StudentProfile
from shared.schemas.scoring import (
    ALL_DIMENSIONS,
    FIRST_FIVE_DIMENSIONS,
    DimensionName,
    DimensionScore,
    RubricDefinition,
)
from shared.schemas.verdict import (
    ChallengeObjection,
    GateInputs,
    GateStatus,
    StabilityLabel,
    VerdictConfig,
    VerdictLabel,
    VerdictRequest,
    WhatIfRequest,
)

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def config() -> VerdictConfig:
    return load_verdict_config(REPO_ROOT / "config" / "verdict_v1_baseline.yaml")


def _make_profile(
    *,
    goal: GoalType = GoalType.PORTFOLIO,
    hours_per_week: float = 15.0,
    weeks_available: int = 12,
    team_size: int = 2,
) -> StudentProfile:
    return StudentProfile(
        user_id="u_test",
        skills=["python", "react", "docker"],
        hours_per_week=hours_per_week,
        weeks_available=weeks_available,
        team_size=team_size,
        compute=ComputeTier.LAPTOP,
        goal=goal,
        interests=["devtools"],
    )


def _make_scores(
    values: dict[DimensionName, float],
    confidences: dict[DimensionName, float] | None = None,
) -> list[DimensionScore]:
    confs = confidences or {}
    return [
        DimensionScore(
            dimension=dim,
            score=values[dim],
            confidence=confs.get(dim, 0.85),
            evidence_ids=[f"card_{i}#c0"],
            features={"n_sources": 4},
            reason=f"Evidence-backed score for {dim.value}",
            rubric_version=f"{dim.value}@v1",
            model="scorer-lora@v1",
        )
        for i, dim in enumerate(ALL_DIMENSIONS)
    ]


def _make_request(
    *,
    scores: list[DimensionScore],
    profile: StudentProfile | None = None,
    gate_inputs: GateInputs | None = None,
    objections: list[ChallengeObjection] | None = None,
) -> VerdictRequest:
    return VerdictRequest(
        idea_id="idea_test",
        version=1,
        run_id="run_test",
        profile=profile or _make_profile(),
        scores=scores,
        gate_inputs=gate_inputs
        or GateInputs(
            n_sources=5,
            n_platforms=3,
            estimated_hours=120.0,
            risk_blocker=None,
            duplicate_product=None,
        ),
        objections=objections or [],
    )


def test_worked_example_section_5_4(config: VerdictConfig) -> None:
    """Matches Project.pdf Section 5.4 exact numbers: 70.5 BORDERLINE -> 73.5 STABLE GO."""
    profile = _make_profile(
        goal=GoalType.PORTFOLIO,
        hours_per_week=20,
        weeks_available=10,
        team_size=1,
    )
    scores = _make_scores(
        {
            DimensionName.DEMAND_PAIN: 3.5,
            DimensionName.COMPETITION: 2.0,
            DimensionName.DIFFERENTIATION: 3.0,
            DimensionName.FEASIBILITY: 4.0,
            DimensionName.RISK: 3.5,
            DimensionName.LEARNING: 4.5,
        },
        # Equal confidences so score perturbation tests demand_pain deterministically
        confidences={
            DimensionName.DEMAND_PAIN: 0.9,
            DimensionName.COMPETITION: 0.9,
            DimensionName.DIFFERENTIATION: 0.9,
            DimensionName.FEASIBILITY: 0.9,
            DimensionName.RISK: 0.9,
            DimensionName.LEARNING: 0.9,
        },
    )
    req = _make_request(scores=scores, profile=profile)
    res = compute_verdict(req, config)

    assert res.score == pytest.approx(70.5, abs=1e-4)
    assert res.verdict == VerdictLabel.GO
    assert res.stability == StabilityLabel.BORDERLINE
    assert res.sensitivity.runs == 14
    # Lowering feasibility weight by 20% (25 -> 20) drops score to ~69.87 and flips GO -> PIVOT
    feas_flips = [
        f for f in res.sensitivity.flips if f.perturbation == "weight:feasibility:-20%"
    ]
    assert len(feas_flips) == 1
    assert feas_flips[0].new_verdict == VerdictLabel.PIVOT
    assert feas_flips[0].new_score == pytest.approx(69.87, abs=0.05)

    # Raising Competition 2.0 -> 3.0 gives 73.5 and stays above 70 under feasibility -20% (~73.07)
    whatif_res = simulate_what_if(
        WhatIfRequest(
            verdict_request=req,
            override_dimension=DimensionName.COMPETITION,
            override_score=3.0,
        ),
        config,
    )
    assert whatif_res.simulated_verdict.version == 2
    assert whatif_res.simulated_verdict.score == pytest.approx(73.5, abs=1e-4)
    assert whatif_res.simulated_verdict.verdict == VerdictLabel.GO
    # Under weight perturbation alone, score stays ~73.07 (>70)
    # Score -1.0 on least-confident dimension (demand_pain 3.5->2.5) is also checked in 14 runs.
    # Verify specifically that raising competition to 3.0 keeps all 12 weight perturbations at GO:
    weight_flips = [
        f
        for f in whatif_res.simulated_verdict.sensitivity.flips
        if f.perturbation.startswith("weight:")
    ]
    assert weight_flips == []


def test_hard_gates_order_and_failures(config: VerdictConfig) -> None:
    strong_scores = _make_scores({d: 4.5 for d in ALL_DIMENSIONS})

    # 1. Evidence gate fail (<3 sources or <2 platforms) -> INSUFFICIENT_EVIDENCE
    r_ev = compute_verdict(
        _make_request(
            scores=strong_scores,
            gate_inputs=GateInputs(n_sources=2, n_platforms=1, estimated_hours=50),
        ),
        config,
    )
    assert r_ev.verdict == VerdictLabel.INSUFFICIENT_EVIDENCE
    assert r_ev.gates.evidence.status == GateStatus.FAIL

    # 2. Feasibility gate fail -> NO-GO stating hours gap
    r_feas = compute_verdict(
        _make_request(
            scores=strong_scores,
            profile=_make_profile(hours_per_week=10, weeks_available=2, team_size=1),  # 20h
            gate_inputs=GateInputs(n_sources=5, n_platforms=3, estimated_hours=80),
        ),
        config,
    )
    assert r_feas.verdict == VerdictLabel.NO_GO
    assert r_feas.gates.feasibility.status == GateStatus.FAIL
    assert "60.0h" in r_feas.gates.feasibility.reason

    # 3. Risk gate fail -> NO-GO naming blocker
    r_risk = compute_verdict(
        _make_request(
            scores=strong_scores,
            gate_inputs=GateInputs(
                n_sources=5,
                n_platforms=3,
                estimated_hours=40,
                risk_blocker="Requires unauthorized LinkedIn scraping",
            ),
        ),
        config,
    )
    assert r_risk.verdict == VerdictLabel.NO_GO
    assert r_risk.gates.risk.status == GateStatus.FAIL
    assert "LinkedIn" in r_risk.gates.risk.reason

    # 4. Duplicate gate fail when differentiation < 3.0 -> NO-GO naming product
    low_diff_scores = _make_scores(
        {
            **{d: 4.5 for d in ALL_DIMENSIONS},
            DimensionName.DIFFERENTIATION: 2.5,
        }
    )
    r_dup_fail = compute_verdict(
        _make_request(
            scores=low_diff_scores,
            gate_inputs=GateInputs(
                n_sources=5,
                n_platforms=3,
                estimated_hours=40,
                duplicate_product="Otter.ai",
            ),
        ),
        config,
    )
    assert r_dup_fail.verdict == VerdictLabel.NO_GO
    assert r_dup_fail.gates.duplicate.status == GateStatus.FAIL
    assert "Otter.ai" in r_dup_fail.gates.duplicate.reason

    # Duplicate gate PASSES when differentiation >= 3.0
    high_diff_scores = _make_scores(
        {
            **{d: 4.5 for d in ALL_DIMENSIONS},
            DimensionName.DIFFERENTIATION: 3.0,
        }
    )
    r_dup_pass = compute_verdict(
        _make_request(
            scores=high_diff_scores,
            gate_inputs=GateInputs(
                n_sources=5,
                n_platforms=3,
                estimated_hours=40,
                duplicate_product="Otter.ai",
            ),
        ),
        config,
    )
    assert r_dup_pass.gates.duplicate.status == GateStatus.PASS
    assert r_dup_pass.verdict == VerdictLabel.GO


def test_same_idea_different_students(config: VerdictConfig) -> None:
    """Large idea is GO for 200h team and NO-GO for 20h solo student."""
    scores = _make_scores({d: 4.4 for d in ALL_DIMENSIONS})
    gates = GateInputs(n_sources=5, n_platforms=3, estimated_hours=150)

    team_profile = _make_profile(hours_per_week=20, weeks_available=10, team_size=1)  # 200h
    solo_profile = _make_profile(hours_per_week=5, weeks_available=4, team_size=1)  # 20h

    team_res = compute_verdict(
        _make_request(scores=scores, profile=team_profile, gate_inputs=gates),
        config,
    )
    solo_res = compute_verdict(
        _make_request(scores=scores, profile=solo_profile, gate_inputs=gates),
        config,
    )

    assert team_res.verdict == VerdictLabel.GO
    assert solo_res.verdict == VerdictLabel.NO_GO
    assert solo_res.gates.feasibility.status == GateStatus.FAIL


def test_threshold_edges_and_floor_breaches(config: VerdictConfig) -> None:
    # Score exactly 70.0 (all dimensions 3.5 -> 3.5 * 20 = 70.0) -> GO
    res_70 = compute_verdict(
        _make_request(scores=_make_scores({d: 3.5 for d in ALL_DIMENSIONS})),
        config,
    )
    assert res_70.score == 70.0
    assert res_70.verdict == VerdictLabel.GO

    # Score just below 70.0 (69.0) -> PIVOT
    res_69 = compute_verdict(
        _make_request(scores=_make_scores({d: 3.45 for d in ALL_DIMENSIONS})),
        config,
    )
    assert res_69.score == 69.0
    assert res_69.verdict == VerdictLabel.PIVOT

    # Score exactly 50.0 (all dimensions 2.5 -> 50.0) -> PIVOT
    res_50 = compute_verdict(
        _make_request(scores=_make_scores({d: 2.5 for d in ALL_DIMENSIONS})),
        config,
    )
    assert res_50.score == 50.0
    assert res_50.verdict == VerdictLabel.PIVOT

    # Score below 50.0 (all dimensions 2.4 -> 48.0) -> NO-GO
    res_48 = compute_verdict(
        _make_request(scores=_make_scores({d: 2.4 for d in ALL_DIMENSIONS})),
        config,
    )
    assert res_48.score == 48.0
    assert res_48.verdict == VerdictLabel.NO_GO

    # Floor breach on each of the first 5 dimensions turns >=70 score into PIVOT
    for dim in FIRST_FIVE_DIMENSIONS:
        vals = {d: 4.8 for d in ALL_DIMENSIONS}
        vals[dim] = 1.4
        res_floor = compute_verdict(_make_request(scores=_make_scores(vals)), config)
        assert res_floor.score >= 70.0
        assert res_floor.verdict == VerdictLabel.PIVOT
        assert res_floor.weakest_dimension == dim

    # Learning below floor does NOT breach floor (Rule: first five dimensions only)
    vals_learn = {d: 4.8 for d in ALL_DIMENSIONS}
    vals_learn[DimensionName.LEARNING] = 1.0
    res_learn = compute_verdict(
        _make_request(
            scores=_make_scores(vals_learn),
            profile=_make_profile(goal=GoalType.STARTUP),
        ),
        config,
    )
    assert res_learn.score >= 70.0
    assert res_learn.verdict == VerdictLabel.GO


def test_confidence_abstention(config: VerdictConfig) -> None:
    scores = _make_scores(
        {d: 4.5 for d in ALL_DIMENSIONS},
        confidences={d: 0.3 for d in ALL_DIMENSIONS},
    )
    # 0.7 * 0.3 + 0.3 * min(1, 3/5) = 0.21 + 0.18 = 0.39 < 0.5
    res = compute_verdict(
        _make_request(
            scores=scores,
            gate_inputs=GateInputs(n_sources=3, n_platforms=2, estimated_hours=40),
        ),
        config,
    )
    assert res.confidence < 0.5
    assert res.verdict == VerdictLabel.INSUFFICIENT_EVIDENCE


def test_challenge_objections_accepted_and_capped(config: VerdictConfig) -> None:
    scores = _make_scores({d: 4.0 for d in ALL_DIMENSIONS})
    objections = [
        ChallengeObjection(
            dimension=DimensionName.COMPETITION,
            claim="Funded competitor X launched",
            evidence_ids=["card_9#c0"],
            accepted=True,
        ),
        ChallengeObjection(
            dimension=DimensionName.COMPETITION,
            claim="Second OSS competitor Y exists",
            evidence_ids=["card_10#c0"],
            accepted=True,
        ),
        ChallengeObjection(
            dimension=DimensionName.COMPETITION,
            claim="Third competitor (should hit 1.0 cap)",
            evidence_ids=["card_11#c0"],
            accepted=True,
        ),
        ChallengeObjection(
            dimension=DimensionName.DEMAND_PAIN,
            claim="Unsupported objection without evidence",
            evidence_ids=[],
            accepted=False,
        ),
    ]
    res = compute_verdict(_make_request(scores=scores, objections=objections), config)
    comp = next(s for s in res.scores if s.dimension == DimensionName.COMPETITION)
    demand = next(s for s in res.scores if s.dimension == DimensionName.DEMAND_PAIN)

    assert comp.score == 3.0  # capped at -1.0 even with 3 accepted objections
    assert comp.confidence == pytest.approx(0.55, abs=1e-4)  # 0.85 - 3*0.1
    assert demand.score == 4.0  # unsupported objection discarded


def test_what_would_make_go_for_pivot(config: VerdictConfig) -> None:
    scores = _make_scores({d: 3.2 for d in ALL_DIMENSIONS})  # 64.0 -> PIVOT
    res = compute_verdict(_make_request(scores=scores), config)
    assert res.verdict == VerdictLabel.PIVOT
    assert len(res.what_would_make_go) >= 1
    assert res.what_would_make_go[0].new_verdict == VerdictLabel.GO


def test_determinism_and_rubrics_valid(config: VerdictConfig) -> None:
    req = _make_request(scores=_make_scores({d: 4.0 for d in ALL_DIMENSIONS}))
    r1 = compute_verdict(req, config)
    r2 = compute_verdict(req, config)
    assert r1.model_dump() == r2.model_dump()

    rubric_files = sorted((REPO_ROOT / "rubrics").glob("*.yaml"))
    assert len(rubric_files) == 6
    for rf in rubric_files:
        data = yaml.safe_load(rf.read_text(encoding="utf-8"))
        rubric = RubricDefinition.model_validate(data)
        assert len(rubric.examples) >= 6


def test_verdict_fastapi_endpoints() -> None:
    with TestClient(app) as client:
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"
        assert "X-Request-ID" in h.headers

        r = client.get("/ready")
        assert r.status_code == 200
        assert r.json()["engine"] == "m11@v1"

        req = _make_request(scores=_make_scores({d: 4.2 for d in ALL_DIMENSIONS}))
        v_resp = client.post("/verdict", json=req.model_dump(mode="json"))
        assert v_resp.status_code == 200
        assert v_resp.json()["verdict"] == "GO"

        w_resp = client.post(
            "/whatif",
            json=WhatIfRequest(
                verdict_request=req,
                override_dimension=DimensionName.COMPETITION,
                override_score=4.5,
            ).model_dump(mode="json"),
        )
        assert w_resp.status_code == 200
        assert w_resp.json()["simulated_verdict"]["version"] == 2

        m_resp = client.get("/metrics")
        assert m_resp.status_code == 200
        assert "verdict_requests_total" in m_resp.text


def test_tuned_verdict_config_matches_k8s_configmap() -> None:
    tuned = load_verdict_config(REPO_ROOT / "config" / "verdict.yaml")
    assert tuned.thresholds.T_go == 72.0
    assert tuned.thresholds.T_no == 52.0
    assert tuned.thresholds.floor == 1.8
    assert tuned.versions.profile_weights == "w2"

    cm_text = (REPO_ROOT / "k8s" / "01-configmaps.yaml").read_text(encoding="utf-8")
    cm_docs = list(yaml.safe_load_all(cm_text))
    verdict_cm = next(d for d in cm_docs if d and d["metadata"]["name"] == "verdict-config")
    k8s_parsed = VerdictConfig.model_validate(yaml.safe_load(verdict_cm["data"]["verdict.yaml"]))
    assert k8s_parsed.model_dump() == tuned.model_dump()
