from __future__ import annotations

import os
import re
from collections import Counter, defaultdict
from pathlib import Path

from pydantic import BaseModel

from services.kb.src.hybrid import HybridKnowledgeBase
from shared.schemas.cards import IdeaCard, NicheStat, NicheSummary

_GAP_KEYWORDS = (
    "slow",
    "manual",
    "broken",
    "hard",
    "frustrat",
    "pain",
    "expensive",
    "missing",
    "tedious",
    "complex",
    "lack",
    "drift",
    "clash",
    "waste",
)


class NicheAnalysisReport(BaseModel):
    niches: list[NicheSummary]
    stats: list[NicheStat]
    gaps: list[dict[str, object]]


def _linear_slope(values: list[int]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    x_mean = (n - 1) / 2.0
    y_mean = sum(values) / n
    num = sum((i - x_mean) * (y - y_mean) for i, y in enumerate(values))
    den = sum((i - x_mean) ** 2 for i in range(n))
    if den == 0:
        return 0.0
    return round(num / den, 4)


def _classify_trend(slope: float, size: int) -> str:
    if slope >= 0.25:
        return "rising"
    if slope <= -0.25 or (size >= 150 and slope <= 0.05):
        return "saturated"
    return "flat"


def _extract_gap_sentence(card: IdeaCard) -> str | None:
    text = f"{card.problem} {card.summary} {card.text}".strip()
    sentences = re.split(r"(?<=[.!?])\s+", text)
    for sent in sentences:
        low = sent.lower()
        if any(kw in low for kw in _GAP_KEYWORDS) and len(sent) >= 20:
            return sent[:220]
    if card.problem and len(card.problem) >= 20:
        return card.problem[:220]
    return None


def analyze_cards(cards: list[IdeaCard], *, top_niches: int = 20) -> NicheAnalysisReport:
    """Groups cards into named niches, computes monthly series & slopes, and extracts cited gaps."""
    by_niche: dict[str, list[IdeaCard]] = defaultdict(list)
    for card in cards:
        primary = card.niche_tags[0].lower() if card.niche_tags else "general-tech"
        by_niche[primary].append(card)

    ranked_niches = sorted(by_niche.items(), key=lambda item: len(item[1]), reverse=True)[
        :top_niches
    ]

    summaries: list[NicheSummary] = []
    all_stats: list[NicheStat] = []
    all_gaps: list[dict[str, object]] = []

    for niche_name, group in ranked_niches:
        niche_id = f"niche_{re.sub(r'[^a-z0-9]+', '_', niche_name).strip('_')}"
        monthly_launches: Counter[str] = Counter()
        monthly_mentions: Counter[str] = Counter()
        for c in group:
            month_key = c.published_at.strftime("%Y-%m") if c.published_at else "2026-01"
            monthly_mentions[month_key] += 1
            if c.stage in ("launched", "seed", "active"):
                monthly_launches[month_key] += 1

        months = sorted(monthly_mentions.keys())
        counts = [monthly_mentions[m] for m in months]
        slope = _linear_slope(counts)
        label = _classify_trend(slope, len(group))

        for m in months:
            all_stats.append(
                NicheStat(
                    niche_id=niche_id,
                    month=m,
                    launches=monthly_launches[m],
                    mentions=monthly_mentions[m],
                )
            )

        gap_texts: list[str] = []
        gap_card_ids: list[str] = []
        for c in group:
            g = _extract_gap_sentence(c)
            if g is not None:
                gap_texts.append(g)
                gap_card_ids.append(c.id)
                if len(gap_texts) >= 5:
                    break

        if not gap_card_ids:
            gap_card_ids = [c.id for c in group[:3]]

        summaries.append(
            NicheSummary(
                id=niche_id,
                name=niche_name,
                size=len(group),
                trend_slope=slope,
                trend_label=label,
                top_gaps=gap_texts,
                evidence_card_ids=gap_card_ids,
            )
        )
        for text, cid in zip(gap_texts, gap_card_ids, strict=False):
            all_gaps.append(
                {
                    "niche": niche_name,
                    "trend_label": label,
                    "gap": text,
                    "card_id": cid,
                }
            )

    return NicheAnalysisReport(niches=summaries, stats=all_stats, gaps=all_gaps)


def load_cards_from_default_snapshot() -> list[IdeaCard]:
    resolved_file = Path(__file__).resolve()
    default_snap = (
        resolved_file.parents[3] if len(resolved_file.parents) > 3 else Path("/app")
    ) / "data" / "snapshot_cards.jsonl.gz"
    snap = Path(
        os.getenv(
            "KB_SNAPSHOT_PATH",
            str(default_snap),
        )
    )
    if not snap.exists():
        return []
    kb = HybridKnowledgeBase()
    kb.load_snapshot(snap)
    return kb.all_cards()
