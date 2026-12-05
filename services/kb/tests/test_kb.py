from __future__ import annotations

from datetime import UTC, date, datetime

from fastapi.testclient import TestClient

from services.kb.src.hybrid import HybridKnowledgeBase
from services.kb.src.main import create_app
from shared.schemas.cards import IdeaCard
from shared.schemas.kb import SearchFilters, SearchRequest


def _sample_cards() -> list[IdeaCard]:
    now = datetime.now(UTC)
    return [
        IdeaCard(
            id="card_hn_1",
            name="SQLDriftGuard",
            summary="Detect Postgres schema drift before migrations break CI.",
            problem="Teams miss column mismatches between Alembic and staging.",
            customer="backend engineers",
            niche_tags=["devtools", "data-infra"],
            stage="launched",
            source="hackernews",
            url="https://news.ycombinator.com/item?id=101/?utm_source=hn",
            published_at=date(2026, 10, 15),
            fetched_at=now,
            text="SQLDriftGuard detects Postgres schema drift in pull requests.",
        ),
        IdeaCard(
            id="card_gh_2",
            name="KubePolicySim",
            summary="Simulate Kubernetes NetworkPolicy rules locally before deploy.",
            problem="Hard to verify default-deny egress rules in kind clusters.",
            customer="devops students",
            niche_tags=["devtools", "security"],
            stage="launched",
            source="github",
            url="https://github.com/acme/kubepolicysim",
            published_at=date(2026, 8, 1),
            fetched_at=now,
            text="KubePolicySim tests Calico NetworkPolicy rules offline.",
        ),
        IdeaCard(
            id="card_yc_3",
            name="ClinicIntakeAI",
            summary="Automated patient intake forms for outpatient clinics.",
            problem="Clinics waste hours transcribing paper forms.",
            customer="small clinics",
            niche_tags=["healthtech", "ai-agents"],
            stage="seed",
            source="yc",
            url="https://www.ycombinator.com/companies/clinicintakeai",
            published_at=date(2026, 5, 10),
            fetched_at=now,
            text="ClinicIntakeAI converts patient notes into structured EHR entries.",
        ),
    ]


def test_idempotent_ingestion_chunk_ids_and_filters() -> None:
    kb = HybridKnowledgeBase()
    cards = _sample_cards()

    added1, dropped1 = kb.ingest_cards(cards)
    assert added1 == 3
    assert dropped1 == 0

    # Re-ingest same cards (including URL with trailing slash) -> 0 added
    dup_card = cards[0].model_copy(
        update={
            "id": "card_hn_dup",
            "url": "https://news.ycombinator.com/item?id=101/",
        }
    )
    added2, dropped2 = kb.ingest_cards([*cards, dup_card])
    assert added2 == 0
    assert dropped2 == 4

    res = kb.search(SearchRequest(query="SQLDriftGuard Postgres drift", top_k=3))
    assert len(res.items) >= 1
    assert res.items[0].card_id == "card_hn_1"
    assert res.items[0].evidence_id.startswith("card_hn_1#c")

    # Source filter
    yc_only = kb.search(
        SearchRequest(
            query="patient intake",
            top_k=5,
            filters=SearchFilters(sources=["yc"]),
        )
    )
    assert [item.source for item in yc_only.items] == ["yc"]

    # Date filter
    recent = kb.search(
        SearchRequest(
            query="Postgres",
            top_k=5,
            filters=SearchFilters(date_from=date(2026, 9, 1)),
        )
    )
    assert all(item.card_id == "card_hn_1" for item in recent.items)


def test_kb_fastapi_endpoints() -> None:
    kb = HybridKnowledgeBase()
    app = create_app(kb=kb)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200

        ingest_resp = client.post(
            "/ingest",
            json={"cards": [c.model_dump(mode="json") for c in _sample_cards()]},
        )
        assert ingest_resp.status_code == 200
        assert ingest_resp.json()["added"] == 3

        search_resp = client.post("/search", json={"query": "NetworkPolicy Calico", "top_k": 2})
        assert search_resp.status_code == 200
        items = search_resp.json()["items"]
        assert items[0]["card_id"] == "card_gh_2"

        ev_id = items[0]["evidence_id"]
        ev_resp = client.get("/evidence", params={"evidence_id": ev_id})
        assert ev_resp.status_code == 200
        assert ev_resp.json()["card_id"] == "card_gh_2"

        stats_resp = client.get("/stats")
        assert stats_resp.status_code == 200
        assert stats_resp.json()["total_cards"] == 3
        assert client.get("/metrics").status_code == 200


def test_gibberish_query_returns_empty_for_u10_abstention() -> None:
    kb = HybridKnowledgeBase()
    now = datetime.now(UTC)
    unrelated_hyper = IdeaCard(
        id="card_yc_hyper",
        name="Hyper",
        summary="Hyper company knowledge graph for sales teams.",
        problem="Sales reps lose call notes across CRM tabs.",
        customer="enterprise sales",
        niche_tags=["saas"],
        stage="seed",
        source="yc",
        url="https://www.ycombinator.com/companies/hyper-crm",
        published_at=date(2026, 7, 1),
        fetched_at=now,
        text="Hyper company brain powered by CRM integrations.",
    )
    kb.ingest_cards([*_sample_cards(), unrelated_hyper])

    res = kb.search(
        SearchRequest(
            query="XyloQuantum Flux 9981 sub-quark hyper-calibrator telemetry for marsupials.",
            top_k=5,
        )
    )
    assert res.items == []


