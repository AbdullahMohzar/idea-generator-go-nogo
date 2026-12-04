from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from services.agentops.src.main import create_app
from services.agentops.src.store import TraceStore
from shared.schemas.trace import TraceKind, TraceRecord


def test_agentops_traces_replay_registry_drift_and_dashboard(tmp_path: Path) -> None:
    store = TraceStore(traces_dir=tmp_path)
    app = create_app(store=store)

    now = datetime.now(UTC)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200

        # Record 2 trace steps under run_99
        for sid, agent, kind, cost, cache_hit in [
            (1, "kb_search", TraceKind.TOOL_CALL, 0.0, True),
            (2, "verdict_engine", TraceKind.DECISION, 0.0005, False),
        ]:
            rec = TraceRecord(
                run_id="run_99",
                step_id=sid,
                agent=agent,
                kind=kind,
                tool="search_kb" if sid == 1 else "compute_verdict",
                input="query",
                output="ok",
                tokens_in=100,
                tokens_out=40,
                cost_usd=cost,
                latency_ms=42,
                model="scorer-lora@v1",
                cache_hit=cache_hit,
                ts=now,
            )
            assert client.post("/trace", json=rec.model_dump(mode="json")).status_code == 200

        tr = client.get("/runs/run_99/trace")
        assert tr.status_code == 200
        assert len(tr.json()) == 2

        rep = client.post("/runs/run_99/replay")
        assert rep.status_code == 200
        assert rep.json()["replayed_steps"] == 2
        assert rep.json()["deterministic_ok"] is True

        reg = client.get("/registry")
        assert reg.status_code == 200
        assert len(reg.json()["rubrics"]) == 6

        drift = client.post(
            "/drift/report",
            json={
                "total_cards": 1782,
                "cards_by_source": {"hackernews": 589, "github": 594, "yc": 599},
                "niche_count": 12,
                "latest_fetched_at": now.isoformat(),
                "verdict_counts": {"GO": 6, "PIVOT": 8, "NO-GO": 4, "INSUFFICIENT_EVIDENCE": 2},
            },
        )
        assert drift.status_code == 200
        assert drift.json()["freshness_ok"] is True
        assert drift.json()["drift_detected"] is False
        assert client.get("/drift/latest").status_code == 200

        dash = client.get("/dashboard")
        assert dash.status_code == 200
        assert dash.json()["total_runs"] == 1
        assert dash.json()["cache_hit_rate"] == 0.5
        assert "agentops_traces_total" in client.get("/metrics").text
