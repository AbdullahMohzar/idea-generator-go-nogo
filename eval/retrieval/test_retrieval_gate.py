from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml

from services.kb.src.hybrid import HybridKnowledgeBase
from shared.schemas.kb import SearchFilters, SearchRequest

REPO_ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT_PATH = REPO_ROOT / "data" / "snapshot_cards.jsonl.gz"
QUERIES_PATH = REPO_ROOT / "eval" / "retrieval" / "queries.yaml"

BASELINE_RECALL_AT_5 = 0.80


def _evaluate_mode(
    kb: HybridKnowledgeBase,
    queries: list[dict[str, object]],
    mode: Literal["vector", "bm25", "hybrid"],
) -> tuple[float, float]:
    hits = 0
    rr_sum = 0.0
    for q in queries:
        expected = set(q["expected_card_ids"])  # type: ignore[arg-type]
        sources = list(q.get("sources") or [])  # type: ignore[arg-type]
        req = SearchRequest(
            query=str(q["query"]),
            top_k=5,
            filters=SearchFilters(sources=sources),
        )
        res = kb.search(req, mode=mode)
        returned_ids = [item.card_id for item in res.items]
        if any(cid in expected for cid in returned_ids):
            hits += 1
        for rank, cid in enumerate(returned_ids, start=1):
            if cid in expected:
                rr_sum += 1.0 / rank
                break
    total = max(1, len(queries))
    return round(hits / total, 4), round(rr_sum / total, 4)


def test_retrieval_quality_gate() -> None:
    assert SNAPSHOT_PATH.exists(), f"Missing snapshot at {SNAPSHOT_PATH}"
    kb = HybridKnowledgeBase()
    kb.load_snapshot(SNAPSHOT_PATH)
    stats = kb.stats()
    assert stats.total_cards >= 1500
    assert len(stats.cards_by_source) >= 3

    raw = yaml.safe_load(QUERIES_PATH.read_text(encoding="utf-8"))
    queries: list[dict[str, object]] = raw["queries"]
    assert len(queries) >= 20

    vec_r5, vec_mrr = _evaluate_mode(kb, queries, "vector")
    bm25_r5, bm25_mrr = _evaluate_mode(kb, queries, "bm25")
    hyb_r5, hyb_mrr = _evaluate_mode(kb, queries, "hybrid")

    print(
        f"\nRetrieval eval ({len(queries)} queries over {stats.total_cards} cards): "
        f"vector(R@5={vec_r5}, MRR={vec_mrr}) | "
        f"bm25(R@5={bm25_r5}, MRR={bm25_mrr}) | "
        f"hybrid+rerank(R@5={hyb_r5}, MRR={hyb_mrr})"
    )

    assert hyb_r5 >= BASELINE_RECALL_AT_5, (
        f"Hybrid Recall@5 ({hyb_r5}) dropped below baseline ({BASELINE_RECALL_AT_5})"
    )
    assert hyb_r5 >= vec_r5, f"Hybrid ({hyb_r5}) should not underperform vector-only ({vec_r5})"
