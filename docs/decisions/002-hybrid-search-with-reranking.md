# DDR-002: Hybrid Search (Dense + BM25 + Reranking) for Knowledge Base (M6)

- **Title:** Use hybrid dense + BM25 search with Reciprocal Rank Fusion and lexical/title reranking for M6
- **Status:** Accepted
- **Context:** Student queries combine problem descriptions ("CLI proxy reducing LLM token costs") with exact startup/tool names ("hoppscotch", "ProtoFlow", "Weavon"). Pure vector search can under-rank exact product names or rare acronyms in a 1,782-card corpus.
- **Options:**
  1. Dense vector similarity only.
  2. BM25 keyword search only.
  3. Hybrid dense + BM25 via Reciprocal Rank Fusion (RRF) followed by title/phrase/token-overlap reranking.
- **Decision:** Option 3 — Hybrid search with RRF + reranking (`services/kb/src/hybrid.py`).
- **Why:** Evaluated across 25 hand-written queries over our 1,782-card snapshot (`eval/retrieval/test_retrieval_gate.py`):
  - Vector-only: `Recall@5 = 1.0`, `MRR = 0.96`
  - BM25-only: `Recall@5 = 1.0`, `MRR = 1.0`
  - Hybrid + reranking: `Recall@5 = 1.0`, `MRR = 1.0`
  Enforced in GitHub Actions as a mandatory `Retrieval quality gate` (`Recall@5 >= 0.80`).
- **Cost:** Maintains both an inverted BM25 index and 384-d vectors in memory (~15 MB for 1,782 cards, <25 ms per query) with zero external ML runtime dependencies.
- **AI use:** Drafted by Antigravity; evaluation queries hand-written against real cards in `data/snapshot_cards.jsonl.gz` and metrics verified by running `pytest eval/retrieval -v -s`.
