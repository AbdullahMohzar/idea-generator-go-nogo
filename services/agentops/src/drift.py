from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, Field


class DriftReportRequest(BaseModel):
    total_cards: int = Field(ge=0)
    cards_by_source: dict[str, int] = Field(default_factory=dict)
    niche_count: int = Field(default=0, ge=0)
    latest_fetched_at: datetime | None = None
    verdict_counts: dict[str, int] = Field(default_factory=dict)
    baseline_verdict_counts: dict[str, int] = Field(
        default_factory=lambda: {
            "GO": 6,
            "PIVOT": 8,
            "NO-GO": 4,
            "INSUFFICIENT_EVIDENCE": 2,
        }
    )


class DriftReport(BaseModel):
    generated_at: datetime
    total_cards: int
    sources_active: int
    niche_count: int
    data_age_hours: float | None = None
    freshness_ok: bool
    verdict_distribution: dict[str, float]
    baseline_distribution: dict[str, float]
    distribution_shift_tvd: float
    drift_detected: bool
    notes: list[str] = Field(default_factory=list)


def _normalize(counts: dict[str, int]) -> dict[str, float]:
    labels = ("GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE")
    total = sum(max(0, counts.get(lbl, 0)) for lbl in labels)
    if total == 0:
        return {lbl: 0.0 for lbl in labels}
    return {lbl: round(max(0, counts.get(lbl, 0)) / total, 4) for lbl in labels}


def compute_drift_report(req: DriftReportRequest) -> DriftReport:
    now = datetime.now(UTC)
    age_hours: float | None = None
    freshness_ok = False
    notes: list[str] = []

    if req.latest_fetched_at is not None:
        dt = req.latest_fetched_at
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        age_hours = round(max(0.0, (now - dt).total_seconds() / 3600.0), 2)
        freshness_ok = age_hours <= 168.0  # 7 days freshness SLA
        if not freshness_ok:
            notes.append(f"Data freshness stale ({age_hours:.1f}h > 168h SLA).")
    else:
        notes.append("No fetched timestamp reported.")

    cur_dist = _normalize(req.verdict_counts)
    base_dist = _normalize(req.baseline_verdict_counts)
    tvd = round(0.5 * sum(abs(cur_dist[k] - base_dist[k]) for k in cur_dist), 4)

    if req.total_cards < 1500:
        notes.append(f"Card coverage below 1500 target ({req.total_cards}).")
    if len(req.cards_by_source) < 3:
        notes.append(f"Active sources below 3 ({len(req.cards_by_source)}).")
    if tvd >= 0.25:
        notes.append(f"Verdict distribution shifted (TVD={tvd:.3f} >= 0.25).")

    drift_detected = (not freshness_ok) or tvd >= 0.25 or len(req.cards_by_source) < 3
    return DriftReport(
        generated_at=now,
        total_cards=req.total_cards,
        sources_active=len(req.cards_by_source),
        niche_count=req.niche_count,
        data_age_hours=age_hours,
        freshness_ok=freshness_ok,
        verdict_distribution=cur_dist,
        baseline_distribution=base_dist,
        distribution_shift_tvd=tvd,
        drift_detected=drift_detected,
        notes=notes,
    )
