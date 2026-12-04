import { motion } from "framer-motion";
import { Activity, DollarSign, RefreshCw, ShieldAlert, Zap } from "lucide-react";
import { useEffect, useState } from "react";
import { apiClient } from "../api/client";
import type { DashboardSummary, DriftReport, TraceRecord } from "../types/api";

interface Props {
  token: string;
}

export function AgentOpsView({ token }: Readonly<Props>) {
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

  const latencyEntries = dashboard ? Object.entries(dashboard.avg_latency_ms_by_agent) : [];
  const maxLatency = Math.max(1, ...latencyEntries.map(([, val]) => val));

  return (
    <div>
      <div className="card">
        <div className="row-between" style={{ marginBottom: 14 }}>
          <h2 style={{ margin: 0 }}>AgenticOps Dashboard (M13)</h2>
          <button type="button" onClick={() => void loadAll()}>
            <RefreshCw size={14} aria-hidden="true" />
            <span>Refresh Metrics</span>
          </button>
        </div>
        {error && <div className="alert alert-error">{error}</div>}
        {dashboard && (
          <div className="grid-4">
            <div className="card-subtle">
              <div className="row-gap muted">
                <DollarSign size={14} aria-hidden="true" />
                <span>Cost / Verdict</span>
              </div>
              <div className="kpi-value">${dashboard.cost_per_verdict.toFixed(4)}</div>
            </div>
            <div className="card-subtle">
              <div className="row-gap muted">
                <Zap size={14} aria-hidden="true" />
                <span>Cache Hit Rate</span>
              </div>
              <div className="kpi-value">{(dashboard.cache_hit_rate * 100).toFixed(1)}%</div>
            </div>
            <div className="card-subtle">
              <div className="row-gap muted">
                <ShieldAlert size={14} aria-hidden="true" />
                <span>Fallbacks / Blocked</span>
              </div>
              <div className="kpi-value">
                {dashboard.fallback_count} / {dashboard.blocked_injections}
              </div>
            </div>
            <div className="card-subtle">
              <div className="row-gap muted">
                <Activity size={14} aria-hidden="true" />
                <span>Total Runs / Approvals</span>
              </div>
              <div className="kpi-value">
                {dashboard.total_runs} / {dashboard.approvals}
              </div>
            </div>
          </div>
        )}
      </div>

      <div className="grid-2">
        {latencyEntries.length > 0 && (
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Average Agent Latency (ms)</h3>
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {latencyEntries.map(([agent, ms]) => (
                <div key={agent}>
                  <div className="row-between" style={{ fontSize: "0.84rem" }}>
                    <code>{agent}</code>
                    <strong>{ms.toFixed(1)} ms</strong>
                  </div>
                  <div className="bar-track" style={{ height: 8, margin: "4px 0" }}>
                    <motion.div
                      className="bar-fill"
                      initial={{ width: 0 }}
                      animate={{ width: `${Math.max(4, (ms / maxLatency) * 100)}%` }}
                      transition={{ duration: 0.45 }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {drift && (
          <div className="card">
            <h3 style={{ marginTop: 0 }}>Latest Drift Report</h3>
            <div className="row-gap" style={{ marginBottom: 10 }}>
              <span className={drift.freshness_ok ? "badge badge-go" : "badge badge-nogo"}>
                Freshness: {drift.freshness_ok ? "OK" : "STALE"}
              </span>
              <span className={drift.drift_detected ? "badge badge-pivot" : "badge badge-cache"}>
                Drift Detected: {String(drift.drift_detected)}
              </span>
            </div>
            <p className="muted">
              Cards: <strong>{drift.total_cards}</strong> · Sources:{" "}
              <strong>{drift.sources_active}</strong> · TVD Shift:{" "}
              <strong>{drift.distribution_shift_tvd}</strong>
            </p>
            <div className="bar-track">
              <div
                className="bar-fill"
                style={{ width: `${Math.min(100, drift.distribution_shift_tvd * 100)}%` }}
              />
            </div>
          </div>
        )}
      </div>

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
