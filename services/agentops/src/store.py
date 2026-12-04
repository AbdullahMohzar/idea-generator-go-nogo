from __future__ import annotations

import os
from collections import defaultdict
from pathlib import Path

from pydantic import BaseModel, Field

from shared.schemas.trace import TraceRecord

_RESOLVED_FILE = Path(__file__).resolve()
DEFAULT_TRACES_DIR = (
    _RESOLVED_FILE.parents[3] if len(_RESOLVED_FILE.parents) > 3 else Path("/app")
) / "traces"


class RunSummary(BaseModel):
    run_id: str
    steps: int
    total_cost_usd: float
    total_latency_ms: int
    tokens_in: int
    tokens_out: int
    cache_hits: int
    errors: int


class DashboardSummary(BaseModel):
    total_runs: int
    total_steps: int
    total_cost_usd: float
    cost_per_verdict: float
    cache_hit_rate: float
    fallback_count: int
    approvals: int
    blocked_injections: int
    avg_latency_ms_by_agent: dict[str, float] = Field(default_factory=dict)
    recent_runs: list[RunSummary] = Field(default_factory=list)


class TraceStore:
    """Persists per-run JSONL trace records on disk and computes AgenticOps metrics."""

    def __init__(self, traces_dir: str | Path | None = None) -> None:
        self.traces_dir = Path(
            traces_dir or os.getenv("TRACES_DIR") or DEFAULT_TRACES_DIR
        )
        self.traces_dir.mkdir(parents=True, exist_ok=True)
        self.approvals_count = 0
        self.blocked_injections_count = 0
        self.fallback_count = 0

    def _run_file(self, run_id: str) -> Path:
        safe_id = "".join(ch for ch in run_id if ch.isalnum() or ch in ("_", "-"))
        return self.traces_dir / f"{safe_id}.jsonl"

    def append(self, record: TraceRecord) -> None:
        path = self._run_file(record.run_id)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(record.model_dump_json() + "\n")

        if record.agent == "critic" and "blocked" in record.output.lower():
            self.blocked_injections_count += 1
        if record.agent == "budget_gate" and "approved" in record.output.lower():
            self.approvals_count += 1
        if record.model and "fallback" in record.model.lower():
            self.fallback_count += 1

    def read_run(self, run_id: str) -> list[TraceRecord]:
        path = self._run_file(run_id)
        if not path.exists():
            return []
        records: list[TraceRecord] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped:
                records.append(TraceRecord.model_validate_json(stripped))
        records.sort(key=lambda r: r.step_id)
        return records

    def list_runs(self) -> list[RunSummary]:
        summaries: list[RunSummary] = []
        for path in sorted(self.traces_dir.glob("*.jsonl"), reverse=True):
            recs = self.read_run(path.stem)
            if not recs:
                continue
            summaries.append(
                RunSummary(
                    run_id=path.stem,
                    steps=len(recs),
                    total_cost_usd=round(sum(r.cost_usd for r in recs), 6),
                    total_latency_ms=sum(r.latency_ms for r in recs),
                    tokens_in=sum(r.tokens_in for r in recs),
                    tokens_out=sum(r.tokens_out for r in recs),
                    cache_hits=sum(1 for r in recs if r.cache_hit),
                    errors=sum(1 for r in recs if r.error is not None),
                )
            )
        return summaries

    def dashboard(self) -> DashboardSummary:
        runs = self.list_runs()
        all_records: list[TraceRecord] = []
        for r in runs:
            all_records.extend(self.read_run(r.run_id))

        total_steps = len(all_records)
        total_cost = round(sum(rec.cost_usd for rec in all_records), 6)
        verdict_steps = sum(1 for rec in all_records if rec.agent == "verdict_engine")
        denom = max(1, verdict_steps or len(runs))
        cache_hits = sum(1 for rec in all_records if rec.cache_hit)

        lat_by_agent: dict[str, list[int]] = defaultdict(list)
        for rec in all_records:
            lat_by_agent[rec.agent].append(rec.latency_ms)

        avg_lat = {
            agent: round(sum(vals) / len(vals), 1)
            for agent, vals in sorted(lat_by_agent.items())
        }
        return DashboardSummary(
            total_runs=len(runs),
            total_steps=total_steps,
            total_cost_usd=total_cost,
            cost_per_verdict=round(total_cost / denom, 6),
            cache_hit_rate=round(cache_hits / max(1, total_steps), 3),
            fallback_count=self.fallback_count,
            approvals=self.approvals_count,
            blocked_injections=self.blocked_injections_count,
            avg_latency_ms_by_agent=avg_lat,
            recent_runs=runs[:20],
        )
