from __future__ import annotations

from datetime import UTC, date, datetime

from fastapi.testclient import TestClient

from services.analyst.src.analyzer import analyze_cards
from services.analyst.src.main import create_app
from shared.schemas.cards import IdeaCard


def test_analyst_rising_and_saturated_niches_with_cited_gaps() -> None:
    now = datetime.now(UTC)
    cards: list[IdeaCard] = []
    # Rising niche: 1 in Jan, 2 in Feb, 4 in Mar
    for idx, m in enumerate([1, 2, 2, 3, 3, 3, 3]):
        cards.append(
            IdeaCard(
                id=f"card_rise_{idx}",
                name=f"AgentTool{idx}",
                summary="Fixes slow manual CI triage workflows.",
                problem="Manual log triage is slow and frustrating for teams.",
                niche_tags=["ai-agents"],
                stage="launched",
                source="hackernews",
                url=f"https://example.com/rise/{idx}",
                published_at=date(2026, m, 10),
                fetched_at=now,
                text="Manual log triage is slow and frustrating.",
            )
        )
    # Declining/saturated niche: 4 in Jan, 2 in Feb, 1 in Mar
    for idx, m in enumerate([1, 1, 1, 1, 2, 2, 3]):
        cards.append(
            IdeaCard(
                id=f"card_sat_{idx}",
                name=f"OldTodo{idx}",
                summary="Basic checklist tool.",
                problem="",
                niche_tags=["todo-apps"],
                stage="launched",
                source="github",
                url=f"https://example.com/sat/{idx}",
                published_at=date(2026, m, 15),
                fetched_at=now,
                text="Simple todo list.",
            )
        )

    report = analyze_cards(cards)
    by_name = {n.name: n for n in report.niches}
    assert by_name["ai-agents"].trend_label == "rising"
    assert by_name["ai-agents"].trend_slope > 0.5
    assert len(by_name["ai-agents"].top_gaps) >= 1
    assert all(cid.startswith("card_rise_") for cid in by_name["ai-agents"].evidence_card_ids)
    assert by_name["todo-apps"].trend_label == "saturated"
    assert by_name["todo-apps"].trend_slope < -0.5

    app = create_app(initial_report=report)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200
        assert len(client.get("/niches").json()["niches"]) == 2
        assert len(client.get("/gaps").json()["gaps"]) >= 1
        assert client.get("/metrics").status_code == 200
