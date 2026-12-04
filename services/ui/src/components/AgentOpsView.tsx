import { useEffect, useState } from "react";
import { apiClient } from "../api/client";
import type { DashboardSummary, DriftReport, TraceRecord } from "../types/api";

interface Props {
  token: string;
}

export function AgentOpsView({ token }: Props) {
  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);
  const [drift, setDrift] = useState<DriftReport | null>(null);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [trace, setTrace] = useState<TraceRecord[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  async function loadAll() {
    setError(null);
    try {
      const { data } = await apiClient.getDashboard(token);
      setDashboard(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "AgenticOps unavailable");
    }
    try {
      const { data } = await apiClient.getDrift(token);
      setDrift(data);
    } catch {
      setDrift(null);
    }
  }

  async function inspectTrace(runId: string) {
    setSelectedRunId(runId);
    const { data } = await apiClient.getRunTrace(token, runId);
    setTrace(data);
  }

  return (
    <div>
      <div className="card">
        <div className="row-between" style={{ marginBottom: 12 }}>
          <h2 style={{ margin: 0 }}>AgenticOps Dashboard (M13)</h2>
          <button type="button" onClick={() => void loadAll()}>
            Refresh Metrics
          </button>
        </div>
        {error && <div className="alert alert-error">{error}</div>}
        {dashboard && (
          <div className="grid-4">
            <div className="card" style={{ margin: 0 }}>
              <div className="muted">Cost / Verdict</div>
              <strong>${dashboard.cost_per_verdict.toFixed(4)}</strong>
            </div>
            <div className="card" style={{ margin: 0 }}>
              <div className="muted">Cache Hit Rate</div>
              <strong>{(dashboard.cache_hit_rate * 100).toFixed(1)}%</strong>
            </div>
            <div className="card" style={{ margin: 0 }}>
              <div className="muted">Fallbacks / Blocked</div>
              <strong>
                {dashboard.fallback_count} / {dashboard.blocked_injections}
              </strong>
            </div>
            <div className="card" style={{ margin: 0 }}>
              <div className="muted">Total Runs / Approvals</div>
              <strong>
                {dashboard.total_runs} / {dashboard.approvals}
              </strong>
            </div>
          </div>
        )}
      </div>

      {drift && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Latest Drift Report</h3>
          <p>
            Cards: <strong>{drift.total_cards}</strong> · Sources:{" "}
            <strong>{drift.sources_active}</strong> · Freshness OK:{" "}
            <strong>{String(drift.freshness_ok)}</strong> · TVD Shift:{" "}
            <strong>{drift.distribution_shift_tvd}</strong>
          </p>
        </div>
      )}

      {dashboard && dashboard.recent_runs.length > 0 && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Recent Traced Runs</h3>
          <table>
            <thead>
              <tr>
                <th>Run ID</th>
                <th>Steps</th>
                <th>Cost (USD)</th>
                <th>Latency (ms)</th>
                <th>Cache Hits</th>
                <th>Inspect</th>
              </tr>
            </thead>
            <tbody>
              {dashboard.recent_runs.map((r) => (
                <tr key={r.run_id}>
                  <td>
                    <code>{r.run_id}</code>
                  </td>
                  <td>{r.steps}</td>
                  <td>${r.total_cost_usd.toFixed(4)}</td>
                  <td>{r.total_latency_ms}</td>
                  <td>{r.cache_hits}</td>
                  <td>
                    <button type="button" onClick={() => void inspectTrace(r.run_id)}>
                      View Trace
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {selectedRunId && trace.length > 0 && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Trace for {selectedRunId}</h3>
          <table>
            <thead>
              <tr>
                <th>Step</th>
                <th>Agent</th>
                <th>Kind</th>
                <th>Tool</th>
                <th>Latency</th>
                <th>Model</th>
                <th>Output</th>
              </tr>
            </thead>
            <tbody>
              {trace.map((t) => (
                <tr key={t.step_id}>
                  <td>{t.step_id}</td>
                  <td>{t.agent}</td>
                  <td>{t.kind}</td>
                  <td>{t.tool ?? "—"}</td>
                  <td>{t.latency_ms} ms</td>
                  <td>{t.model ?? "—"}</td>
                  <td>{t.output}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
