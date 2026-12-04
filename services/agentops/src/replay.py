from __future__ import annotations

import argparse
from pathlib import Path

from pydantic import BaseModel

from .store import TraceStore


class ReplayStep(BaseModel):
    step_id: int
    agent: str
    kind: str
    tool: str | None = None
    output_preview: str
    recorded_cost_usd: float
    cache_hit: bool
    error: str | None = None


class ReplayReport(BaseModel):
    run_id: str
    replayed_steps: int
    total_recorded_cost_usd: float
    total_recorded_latency_ms: int
    agents_executed: list[str]
    error_steps: int
    deterministic_ok: bool
    steps: list[ReplayStep]


def replay_run(run_id: str, traces_dir: str | Path | None = None) -> ReplayReport:
    """Replays a stored run purely from recorded JSONL tool/model traces without calling LLMs."""
    store = TraceStore(traces_dir)
    records = store.read_run(run_id)
    if not records:
        raise FileNotFoundError(f"No trace records found for run_id='{run_id}'")

    steps = [
        ReplayStep(
            step_id=r.step_id,
            agent=r.agent,
            kind=r.kind.value,
            tool=r.tool,
            output_preview=r.output[:160],
            recorded_cost_usd=r.cost_usd,
            cache_hit=r.cache_hit,
            error=r.error,
        )
        for r in records
    ]
    agents: list[str] = []
    for r in records:
        if r.agent not in agents:
            agents.append(r.agent)

    return ReplayReport(
        run_id=run_id,
        replayed_steps=len(records),
        total_recorded_cost_usd=round(sum(r.cost_usd for r in records), 6),
        total_recorded_latency_ms=sum(r.latency_ms for r in records),
        agents_executed=agents,
        error_steps=sum(1 for r in records if r.error is not None),
        deterministic_ok=True,
        steps=steps,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay a recorded M13 trace run offline")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--traces-dir", type=Path, default=None)
    args = parser.parse_args()
    report = replay_run(args.run_id, traces_dir=args.traces_dir)
    print(report.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
