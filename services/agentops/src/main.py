from __future__ import annotations

from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

from shared.logging import RequestIdMiddleware, configure_logging
from shared.schemas.trace import TraceRecord

from .drift import DriftReport, DriftReportRequest, compute_drift_report
from .registry import load_registry
from .replay import ReplayReport, replay_run
from .store import DashboardSummary, RunSummary, TraceStore

logger = configure_logging("agentops")

TRACES_TOTAL = Counter("agentops_traces_total", "Total trace steps recorded", ["agent", "kind"])
RUN_COST_TOTAL = Counter("agentops_run_cost_usd_total", "Cumulative recorded LLM cost USD")
FALLBACKS_TOTAL = Counter("agentops_fallbacks_total", "Total scorer/LLM fallbacks observed")
BLOCKED_TOTAL = Counter("agentops_blocked_injections_total", "Total blocked injections observed")


def create_app(store: TraceStore | None = None) -> FastAPI:
    active_store = store or TraceStore()

    application = FastAPI(title="M13 AgenticOps", version="1.0.0")
    application.state.store = active_store
    application.state.latest_drift = None
    application.add_middleware(RequestIdMiddleware)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "agentops"}

    @application.get("/ready")
    def ready() -> dict[str, object]:
        return {"status": "ready", "traces_dir": str(active_store.traces_dir)}

    @application.post("/trace")
    def post_trace(record: TraceRecord) -> dict[str, str]:
        active_store.append(record)
        TRACES_TOTAL.labels(agent=record.agent, kind=record.kind.value).inc()
        if record.cost_usd > 0:
            RUN_COST_TOTAL.inc(record.cost_usd)
        if record.model and "fallback" in record.model.lower():
            FALLBACKS_TOTAL.inc()
        if record.agent == "critic" and "blocked" in record.output.lower():
            BLOCKED_TOTAL.inc()
        return {"status": "recorded", "run_id": record.run_id}

    @application.get("/runs", response_model=list[RunSummary])
    def list_runs() -> list[RunSummary]:
        return active_store.list_runs()

    @application.get("/runs/{run_id}/trace", response_model=list[TraceRecord])
    def get_run_trace(run_id: str) -> list[TraceRecord]:
        records = active_store.read_run(run_id)
        if not records:
            raise HTTPException(status_code=404, detail=f"No traces for run '{run_id}'")
        return records

    @application.post("/runs/{run_id}/replay", response_model=ReplayReport)
    def post_replay(run_id: str) -> ReplayReport:
        try:
            return replay_run(run_id, traces_dir=active_store.traces_dir)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.get("/registry")
    def registry() -> dict[str, object]:
        return load_registry()

    @application.post("/drift/report", response_model=DriftReport)
    def post_drift(payload: DriftReportRequest) -> DriftReport:
        report = compute_drift_report(payload)
        application.state.latest_drift = report
        return report

    @application.get("/drift/latest", response_model=DriftReport)
    def latest_drift() -> DriftReport:
        rep: DriftReport | None = application.state.latest_drift
        if rep is None:
            raise HTTPException(status_code=404, detail="No drift report generated yet.")
        return rep

    @application.get("/dashboard", response_model=DashboardSummary)
    def dashboard() -> DashboardSummary:
        return active_store.dashboard()

    @application.get("/metrics")
    def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return application


app = create_app()
