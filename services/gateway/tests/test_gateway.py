from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from services.gateway.src.config import GatewaySettings
from services.gateway.src.db.session import DatabaseManager
from services.gateway.src.main import create_app
from services.gateway.src.providers.cache import InMemoryCacheProvider
from services.gateway.src.providers.rate_limit import InMemoryRateLimiter
from shared.schemas.scoring import ALL_DIMENSIONS, DimensionName, DimensionScore
from shared.schemas.verdict import (
    GateDetail,
    GatesReport,
    GateStatus,
    SensitivityResult,
    StabilityLabel,
    VerdictLabel,
    VerdictResult,
    VerdictVersions,
)

REPO_ROOT = Path(__file__).resolve().parents[3]


def _run_alembic_upgrade(db_file: Path) -> None:
    alembic_cfg = Config(str(REPO_ROOT / "services" / "gateway" / "alembic.ini"))
    alembic_cfg.set_main_option(
        "script_location", str(REPO_ROOT / "services" / "gateway" / "alembic")
    )
    prev = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    try:
        command.upgrade(alembic_cfg, "head")
    finally:
        if prev is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev


def _sample_verdict(
    *,
    idea_id: str,
    version: int = 1,
    score: float = 74.0,
    verdict: VerdictLabel = VerdictLabel.GO,
    dim_offset: float = 0.0,
) -> VerdictResult:
    scores = [
        DimensionScore(
            dimension=dim,
            score=min(5.0, max(0.0, 3.7 + dim_offset + (i * 0.1))),
            confidence=0.85,
            evidence_ids=[f"card_{i}#c0"],
            features={"n_sources": 4},
            reason=f"Evidence for {dim.value}",
            rubric_version=f"{dim.value}@v1",
            model="scorer-lora@v1",
        )
        for i, dim in enumerate(ALL_DIMENSIONS)
    ]
    ok_gate = GateDetail(status=GateStatus.PASS, reason="ok")
    return VerdictResult(
        idea_id=idea_id,
        version=version,
        run_id="run_sample_1",
        verdict=verdict,
        stability=StabilityLabel.STABLE,
        score=score,
        confidence=0.86,
        gates=GatesReport(
            evidence=ok_gate,
            feasibility=ok_gate,
            risk=ok_gate,
            duplicate=ok_gate,
        ),
        weights={d.value: 16.67 for d in ALL_DIMENSIONS},
        thresholds={"T_go": 70.0, "T_no": 50.0, "floor": 1.5},
        scores=scores,
        weakest_dimension=DimensionName.DEMAND_PAIN,
        reason="Meets threshold.",
        what_would_make_go=[],
        sensitivity=SensitivityResult(runs=14, flipped=0, flips=[]),
        versions=VerdictVersions(engine="m11@v1", rubrics="r1", profile_weights="w1"),
    )


@pytest.fixture
def gateway_client(
    tmp_path: Path,
) -> Iterator[tuple[TestClient, DatabaseManager, InMemoryCacheProvider]]:
    db_file = tmp_path / "test_gateway.db"
    _run_alembic_upgrade(db_file)

    settings = GatewaySettings(
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        redis_url="redis://unused:6379/0",
        jwt_secret="test-secret-key-at-least-32-characters-long",
        rate_limit_requests=100,
        rate_limit_window_seconds=60,
    )
    db = DatabaseManager(settings.database_url)
    cache = InMemoryCacheProvider()
    limiter = InMemoryRateLimiter()
    app = create_app(settings=settings, db=db, cache=cache, rate_limiter=limiter)
    with TestClient(app) as client:
        yield client, db, cache


def test_alembic_creates_all_14_tables(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_check.db"
    _run_alembic_upgrade(db_file)
    sync_engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        tables = set(inspect(sync_engine).get_table_names())
    finally:
        sync_engine.dispose()

    expected = {
        "users",
        "profiles",
        "ideas",
        "idea_versions",
        "verdicts",
        "dimension_scores",
        "approvals",
        "traces_index",
        "conversations",
        "cards",
        "card_sources",
        "niches",
        "niche_stats",
        "ingestion_runs",
    }
    assert expected.issubset(tables)


def test_auth_register_login_and_duplicate_conflict(
    gateway_client: tuple[TestClient, DatabaseManager, InMemoryCacheProvider],
) -> None:
    client, _, _ = gateway_client

    # Unauthenticated profile fails with 401
    assert client.get("/profile").status_code == 401

    reg = client.post(
        "/auth/register",
        json={"email": "student@nu.edu.pk", "password": "strong-password-123"},
    )
    assert reg.status_code == 201
    data = reg.json()
    assert data["access_token"]
    assert data["user"]["email"] == "student@nu.edu.pk"
    assert data["profile"]["profile_version"] == 1

    # Duplicate email returns 409
    dup = client.post(
        "/auth/register",
        json={"email": "student@nu.edu.pk", "password": "strong-password-123"},
    )
    assert dup.status_code == 409

    # Wrong password returns 401
    bad = client.post(
        "/auth/login",
        json={"email": "student@nu.edu.pk", "password": "wrong-password"},
    )
    assert bad.status_code == 401

    # Valid login returns 200 with bearer token
    ok = client.post(
        "/auth/login",
        json={"email": "student@nu.edu.pk", "password": "strong-password-123"},
    )
    assert ok.status_code == 200
    assert ok.json()["access_token"]


def test_profile_and_versioned_verdict_caching(
    gateway_client: tuple[TestClient, DatabaseManager, InMemoryCacheProvider],
) -> None:
    client, _, _ = gateway_client
    reg = client.post(
        "/auth/register",
        json={"email": "cache@nu.edu.pk", "password": "password-12345"},
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    # First GET /profile -> MISS, second -> HIT
    p1 = client.get("/profile", headers=headers)
    assert p1.status_code == 200
    assert p1.headers["X-Cache"] == "MISS"
    assert p1.json()["profile_version"] == 1

    p2 = client.get("/profile", headers=headers)
    assert p2.status_code == 200
    assert p2.headers["X-Cache"] == "HIT"

    # Create idea and save verdict for profile_version=1
    idea = client.post(
        "/ideas",
        headers=headers,
        json={
            "title": "CI RAG Gate",
            "text": "Deterministic retrieval quality gate for CI pull requests.",
            "source": "own",
        },
    ).json()
    idea_id = idea["id"]

    verdict_v1 = _sample_verdict(idea_id=idea_id, version=1, score=76.5)
    save1 = client.post(
        f"/ideas/{idea_id}/verdicts",
        headers=headers,
        json={"version": 1, "verdict": verdict_v1.model_dump(mode="json")},
    )
    assert save1.status_code == 200

    # First verdict fetch -> MISS, second -> HIT, cache key includes pv=1 and rv=r1
    v_miss = client.get(f"/ideas/{idea_id}/verdict", headers=headers)
    assert v_miss.status_code == 200
    assert v_miss.headers["X-Cache"] == "MISS"
    assert ":pv=1:rv=r1:ev=m11@v1" in v_miss.headers["X-Cache-Key"]

    v_hit = client.get(f"/ideas/{idea_id}/verdict", headers=headers)
    assert v_hit.status_code == 200
    assert v_hit.headers["X-Cache"] == "HIT"

    # Update profile -> bumps profile_version to 2
    upd = client.put(
        "/profile",
        headers=headers,
        json={"hours_per_week": 25.0, "skills": ["python", "docker"]},
    )
    assert upd.status_code == 200
    assert upd.json()["profile_version"] == 2

    # Next GET /profile is MISS (version changed)
    p3 = client.get("/profile", headers=headers)
    assert p3.headers["X-Cache"] == "MISS"

    # Old pv=1 cached verdict is NOT returned for pv=2!
    stale_check = client.get(f"/ideas/{idea_id}/verdict", headers=headers)
    assert stale_check.status_code == 404

    # Saving verdict for pv=2 caches under pv=2 cleanly
    save2 = client.post(
        f"/ideas/{idea_id}/verdicts",
        headers=headers,
        json={"version": 1, "verdict": verdict_v1.model_dump(mode="json")},
    )
    assert save2.status_code == 200
    v_pv2 = client.get(f"/ideas/{idea_id}/verdict", headers=headers)
    assert v_pv2.status_code == 200
    assert v_pv2.headers["X-Cache"] == "MISS"
    assert ":pv=2:rv=r1:ev=m11@v1" in v_pv2.headers["X-Cache-Key"]


def test_ideas_versions_and_compare_six_dimensions(
    gateway_client: tuple[TestClient, DatabaseManager, InMemoryCacheProvider],
) -> None:
    client, _, _ = gateway_client
    reg = client.post(
        "/auth/register",
        json={"email": "compare@nu.edu.pk", "password": "password-12345"},
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    idea_a = client.post(
        "/ideas",
        headers=headers,
        json={"title": "Idea Alpha", "text": "Automated SQL migration checker for teams."},
    ).json()
    idea_b = client.post(
        "/ideas",
        headers=headers,
        json={"title": "Idea Beta", "text": "Offline Urdu clinic intake form assistant."},
    ).json()

    client.post(
        f"/ideas/{idea_a['id']}/verdicts",
        headers=headers,
        json={
            "version": 1,
            "verdict": _sample_verdict(
                idea_id=idea_a["id"], score=78.0, verdict=VerdictLabel.GO, dim_offset=0.4
            ).model_dump(mode="json"),
        },
    )
    client.post(
        f"/ideas/{idea_b['id']}/verdicts",
        headers=headers,
        json={
            "version": 1,
            "verdict": _sample_verdict(
                idea_id=idea_b["id"], score=62.0, verdict=VerdictLabel.PIVOT, dim_offset=-0.3
            ).model_dump(mode="json"),
        },
    )

    listed = client.get("/ideas", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 2

    versions = client.get(f"/ideas/{idea_a['id']}/versions", headers=headers)
    assert versions.status_code == 200
    assert len(versions.json()) == 1
    assert versions.json()[0]["version"] == 1

    cmp_resp = client.get(
        f"/compare?idea_a={idea_a['id']}&idea_b={idea_b['id']}",
        headers=headers,
    )
    assert cmp_resp.status_code == 200
    body = cmp_resp.json()
    assert body["idea_a_verdict"] == "GO"
    assert body["idea_b_verdict"] == "PIVOT"
    assert len(body["dimensions"]) == 6
    assert all(d["delta"] is not None for d in body["dimensions"])


def test_rate_limit_health_ready_and_metrics(tmp_path: Path) -> None:
    db_file = tmp_path / "rl_ready.db"
    _run_alembic_upgrade(db_file)
    settings = GatewaySettings(
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        redis_url="redis://unused:6379/0",
        jwt_secret="test-secret-key-at-least-32-characters-long",
        rate_limit_requests=2,
        rate_limit_window_seconds=60,
    )
    db = DatabaseManager(settings.database_url)
    cache = InMemoryCacheProvider()
    limiter = InMemoryRateLimiter()
    app = create_app(settings=settings, db=db, cache=cache, rate_limiter=limiter)

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200

        # 2 allowed requests to rate-limited route, 3rd returns 429 with Retry-After
        r1 = client.post("/auth/login", json={"email": "a@b.com", "password": "x"})
        r2 = client.post("/auth/login", json={"email": "a@b.com", "password": "x"})
        r3 = client.post("/auth/login", json={"email": "a@b.com", "password": "x"})
        assert r1.status_code == 401
        assert r2.status_code == 401
        assert r3.status_code == 429
        assert "Retry-After" in r3.headers

        # Break Redis ping -> /ready returns 503 naming redis, /health stays 200
        async def fail_ping() -> None:
            raise ConnectionError("redis down")

        cache.ping = fail_ping  # type: ignore[method-assign]
        assert client.get("/health").status_code == 200
        ready_fail = client.get("/ready")
        assert ready_fail.status_code == 503
        assert "redis" in ready_fail.json()["detail"].lower()

        m = client.get("/metrics")
        assert m.status_code == 200
        assert "gateway_requests_total" in m.text


def test_whatif_creates_persisted_version_2(
    gateway_client: tuple[TestClient, DatabaseManager, InMemoryCacheProvider],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, _ = gateway_client
    reg = client.post(
        "/auth/register",
        json={"email": "whatif@nu.edu.pk", "password": "password-12345"},
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    idea = client.post(
        "/ideas",
        headers=headers,
        json={"title": "Versioned Idea", "text": "Initial version 1 idea text."},
    ).json()
    verdict_v1 = _sample_verdict(idea_id=idea["id"], score=65.0, verdict=VerdictLabel.PIVOT)
    verdict_v2 = _sample_verdict(idea_id=idea["id"], score=74.0, verdict=VerdictLabel.GO)

    async def fake_orch_post(
        _container: object,
        _path: str,
        _payload: dict[str, object],
    ) -> dict[str, object]:
        sim_v2 = verdict_v2.model_copy(update={"version": 2}).model_dump(mode="json")
        return {
            "baseline_verdict": verdict_v1.model_dump(mode="json"),
            "simulated_verdict": sim_v2,
            "applied_change": "competition=4.5",
        }

    from services.gateway.src.routes import workflows as wf_routes

    monkeypatch.setattr(wf_routes, "_orch_post", fake_orch_post)
    resp = client.post(
        f"/ideas/{idea['id']}/whatif",
        headers=headers,
        json={"run_id": "run_fake", "override_dimension": "competition", "override_score": 4.5},
    )
    assert resp.status_code == 200
    assert resp.json()["simulated_verdict"]["version"] == 2

    versions = client.get(f"/ideas/{idea['id']}/versions", headers=headers)
    assert versions.status_code == 200
    assert [v["version"] for v in versions.json()] == [1, 2]

