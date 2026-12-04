from __future__ import annotations

import gzip
import hashlib
import math
import re
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from shared.schemas.cards import IdeaCard
from shared.schemas.kb import KBStatsResponse, SearchFilters, SearchRequest, SearchResponse
from shared.schemas.scoring import EvidenceItem

from .chunker import Chunk, canonicalize_url, chunk_card, normalized_name_key

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")
_QUERY_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "are",
        "was",
        "were",
        "have",
        "has",
        "had",
        "not",
        "but",
        "into",
        "their",
        "there",
        "your",
        "our",
        "can",
        "will",
        "use",
        "using",
        "used",
        "app",
        "tool",
        "tools",
        "system",
        "idea",
        "ideas",
        "project",
        "projects",
        "platform",
        "build",
        "make",
        "new",
        "help",
        "helps",
        "users",
        "user",
        "about",
        "more",
        "very",
        "just",
        "like",
        "what",
        "when",
        "where",
        "how",
        "who",
        "all",
        "any",
        "some",
        "out",
        "over",
        "only",
        "also",
        "other",
        "than",
        "then",
        "them",
        "they",
        "you",
        "its",
        "it",
        "is",
        "in",
        "on",
        "of",
        "to",
        "by",
        "as",
        "at",
        "an",
        "or",
        "be",
        "we",
        "my",
        "no",
    }
)


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def extract_content_tokens(text: str) -> list[str]:
    tokens = tokenize(text)
    filtered = [tok for tok in tokens if tok not in _QUERY_STOPWORDS]
    return filtered or tokens


class HashedNGramEmbedder:
    """Fast, deterministic, zero-download dense vector embedder for semantic/lexical vectors."""

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = tokenize(text)
        if not tokens:
            return vec

        for tok in tokens:
            self._add_feature(vec, f"w:{tok}", 1.0)
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    self._add_feature(vec, f"c:{tok[i:i+3]}", 0.35)

        for i in range(len(tokens) - 1):
            self._add_feature(vec, f"b:{tokens[i]}_{tokens[i+1]}", 0.8)

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            return [v / norm for v in vec]
        return vec

    def _add_feature(self, vec: list[float], feat: str, weight: float) -> None:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest, "little")
        idx = h % self.dim
        sign = 1.0 if ((h >> 1) & 1) else -1.0
        vec[idx] += sign * weight


def cosine_similarity(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=False))


class BM25Index:
    """Okapi BM25 inverted index over chunk tokens."""

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self._doc_len: dict[int, int] = {}
        self._doc_tf: dict[int, Counter[str]] = {}
        self._postings: dict[str, list[int]] = defaultdict(list)
        self._total_len = 0

    def add_document(self, doc_idx: int, tokens: list[str]) -> None:
        tf = Counter(tokens)
        self._doc_len[doc_idx] = len(tokens)
        self._doc_tf[doc_idx] = tf
        self._total_len += len(tokens)
        for term in tf:
            self._postings[term].append(doc_idx)

    def score_candidates(
        self,
        query_tokens: list[str],
        allowed_indices: set[int],
    ) -> list[tuple[int, float]]:
        n_docs = len(self._doc_len)
        if n_docs == 0 or not query_tokens:
            return []
        avgdl = max(1.0, self._total_len / n_docs)

        scores: dict[int, float] = defaultdict(float)
        for term in set(query_tokens):
            postings = self._postings.get(term)
            if not postings:
                continue
            df = len(postings)
            idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
            for doc_idx in postings:
                if doc_idx not in allowed_indices:
                    continue
                tf = self._doc_tf[doc_idx][term]
                dl = self._doc_len[doc_idx]
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / avgdl))
                scores[doc_idx] += idf * ((tf * (self.k1 + 1.0)) / max(denom, 1e-9))

        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return ranked


class HybridKnowledgeBase:
    """In-memory hybrid vector + BM25 + reranked knowledge base backed by IdeaCard snapshots."""

    def __init__(self, embedder: HashedNGramEmbedder | None = None) -> None:
        self._embedder = embedder or HashedNGramEmbedder()
        self._cards: dict[str, IdeaCard] = {}
        self._seen_urls: set[str] = set()
        self._seen_names: set[str] = set()
        self._chunks: list[Chunk] = []
        self._chunk_by_id: dict[str, Chunk] = {}
        self._vectors: list[list[float]] = []
        self._bm25 = BM25Index()

    def ingest_cards(self, cards: list[IdeaCard]) -> tuple[int, int]:
        added = 0
        dropped = 0
        for card in cards:
            canon_url = canonicalize_url(card.url)
            name_key = normalized_name_key(card)
            if (
                card.id in self._cards
                or canon_url in self._seen_urls
                or name_key in self._seen_names
            ):
                dropped += 1
                continue

            self._cards[card.id] = card
            self._seen_urls.add(canon_url)
            self._seen_names.add(name_key)
            for chunk in chunk_card(card):
                idx = len(self._chunks)
                self._chunks.append(chunk)
                self._chunk_by_id[chunk.evidence_id] = chunk
                self._vectors.append(self._embedder.embed(chunk.quote))
                self._bm25.add_document(idx, tokenize(chunk.quote))
            added += 1
        return added, dropped

    def load_snapshot(self, path: str | Path) -> tuple[int, int]:
        resolved = Path(path)
        if not resolved.exists():
            raise FileNotFoundError(f"Snapshot file not found: {resolved}")
        cards: list[IdeaCard] = []
        opener = gzip.open if resolved.suffix == ".gz" else open
        with opener(resolved, "rt", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if stripped:
                    cards.append(IdeaCard.model_validate_json(stripped))
        return self.ingest_cards(cards)

    @staticmethod
    def save_snapshot(cards: list[IdeaCard], path: str | Path) -> None:
        resolved = Path(path)
        resolved.parent.mkdir(parents=True, exist_ok=True)
        opener = gzip.open if resolved.suffix == ".gz" else open
        with opener(resolved, "wt", encoding="utf-8") as fh:
            for card in cards:
                fh.write(card.model_dump_json() + "\n")

    def get_card(self, card_id: str) -> IdeaCard | None:
        return self._cards.get(card_id)

    def get_evidence(self, evidence_id: str) -> EvidenceItem | None:
        chunk = self._chunk_by_id.get(evidence_id)
        if chunk is None:
            return None
        return EvidenceItem(
            evidence_id=chunk.evidence_id,
            card_id=chunk.card_id,
            quote=chunk.quote,
            source=chunk.source,
            url=chunk.url,
            retrieved_at=datetime.now(UTC),
        )

    def all_cards(self) -> list[IdeaCard]:
        return list(self._cards.values())

    def stats(self) -> KBStatsResponse:
        by_source: dict[str, int] = Counter()
        niches: set[str] = set()
        latest: datetime | None = None
        for card in self._cards.values():
            by_source[card.source] += 1
            niches.update(card.niche_tags)
            if latest is None or card.fetched_at > latest:
                latest = card.fetched_at
        return KBStatsResponse(
            total_cards=len(self._cards),
            total_chunks=len(self._chunks),
            cards_by_source=dict(by_source),
            latest_fetched_at=latest,
            niche_count=len(niches),
        )

    def _matches_filters(self, chunk: Chunk, filters: SearchFilters) -> bool:
        if filters.sources and chunk.source.lower() not in {s.lower() for s in filters.sources}:
            return False
        if filters.niches:
            want_niches = {n.lower() for n in filters.niches}
            if not (want_niches & {t.lower() for t in chunk.niche_tags}):
                return False
        if filters.date_from is not None and (
            chunk.published_at is None or chunk.published_at < filters.date_from
        ):
            return False
        return not (
            filters.date_to is not None
            and (chunk.published_at is None or chunk.published_at > filters.date_to)
        )

    def _rerank_score(
        self,
        *,
        query: str,
        query_tokens: list[str],
        chunk: Chunk,
        rrf_score: float,
    ) -> float:
        q_lower = query.lower().strip()
        name_lower = chunk.name.lower()
        quote_lower = chunk.quote.lower()

        bonus = 0.0
        if q_lower and q_lower in name_lower:
            bonus += 0.30
        elif q_lower and q_lower in quote_lower:
            bonus += 0.12

        if query_tokens:
            chunk_toks = set(tokenize(chunk.quote))
            overlap = len(set(query_tokens) & chunk_toks) / len(set(query_tokens))
            bonus += 0.15 * overlap

            name_toks = set(tokenize(chunk.name))
            name_overlap = len(set(query_tokens) & name_toks) / len(set(query_tokens))
            bonus += 0.15 * name_overlap

        return rrf_score + bonus

    def search(
        self,
        request: SearchRequest,
        *,
        mode: Literal["hybrid", "vector", "bm25"] = "hybrid",
    ) -> SearchResponse:
        allowed_indices = {
            idx
            for idx, chunk in enumerate(self._chunks)
            if self._matches_filters(chunk, request.filters)
        }
        if not allowed_indices:
            return SearchResponse(query=request.query, items=[], total_candidates=0)

        query_vec = self._embedder.embed(request.query)
        content_tokens = extract_content_tokens(request.query)
        unique_content = set(content_tokens)
        min_overlap = 2 if len(unique_content) >= 4 else 1
        q_lower = request.query.lower().strip()

        vec_ranked = sorted(
            (
                (idx, cosine_similarity(query_vec, self._vectors[idx]))
                for idx in allowed_indices
            ),
            key=lambda x: x[1],
            reverse=True,
        )[:60]
        bm25_ranked = self._bm25.score_candidates(content_tokens, allowed_indices)[:60]
        vec_score_map = dict(vec_ranked)

        scored_chunks: list[tuple[int, float]] = []
        if mode == "vector":
            scored_chunks = [(idx, sc) for idx, sc in vec_ranked if sc >= 0.16]
        elif mode == "bm25":
            scored_chunks = bm25_ranked
        else:
            rrf: dict[int, float] = defaultdict(float)
            for rank, (idx, _) in enumerate(vec_ranked, start=1):
                rrf[idx] += 1.0 / (60.0 + rank)
            for rank, (idx, _) in enumerate(bm25_ranked, start=1):
                rrf[idx] += 1.0 / (60.0 + rank)

            relevant_indices: list[tuple[int, float]] = []
            n_unique = max(1, len(unique_content))
            for idx, base_rrf in rrf.items():
                chunk = self._chunks[idx]
                chunk_toks = set(tokenize(f"{chunk.name} {chunk.quote}"))
                matched = len(unique_content & chunk_toks)
                overlap_ratio = matched / n_unique
                exact_name_hit = bool(q_lower and q_lower in chunk.name.lower())
                if exact_name_hit or (
                    matched >= min_overlap
                    and (overlap_ratio >= 0.22 or vec_score_map.get(idx, 0.0) >= 0.35)
                ):
                    relevant_indices.append((idx, base_rrf))

            scored_chunks = sorted(
                (
                    (
                        idx,
                        self._rerank_score(
                            query=request.query,
                            query_tokens=content_tokens,
                            chunk=self._chunks[idx],
                            rrf_score=base_rrf,
                        ),
                    )
                    for idx, base_rrf in relevant_indices
                ),
                key=lambda x: x[1],
                reverse=True,
            )

        # Deduplicate results by card_id (keep highest scoring chunk per card)
        seen_cards: set[str] = set()
        items: list[EvidenceItem] = []
        now = datetime.now(UTC)
        for idx, score in scored_chunks:
            chunk = self._chunks[idx]
            if chunk.card_id in seen_cards:
                continue
            seen_cards.add(chunk.card_id)
            items.append(
                EvidenceItem(
                    evidence_id=chunk.evidence_id,
                    card_id=chunk.card_id,
                    quote=chunk.quote,
                    source=chunk.source,
                    url=chunk.url,
                    retrieved_at=now,
                    score=round(score, 4),
                )
            )
            if len(items) >= request.top_k:
                break

        return SearchResponse(
            query=request.query,
            items=items,
            total_candidates=len(allowed_indices),
            cache_hit=False,
        )
