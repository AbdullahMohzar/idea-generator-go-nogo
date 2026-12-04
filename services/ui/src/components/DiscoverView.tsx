import { useState, type FormEvent } from "react";
import { apiClient } from "../api/client";
import type { RunEvent, RunState } from "../types/api";
import { LiveProgressPanel } from "./LiveProgressPanel";
import { VerdictCard } from "./VerdictCard";

interface Props {
  token: string;
}

export function DiscoverView({ token }: Props) {
  const [nicheWish, setNicheWish] = useState("");
  const [runState, setRunState] = useState<RunState | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [selectedCandidate, setSelectedCandidate] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleDiscover(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setSelectedCandidate(null);
    try {
      const { data } = await apiClient.discover(token, nicheWish, 4);
      setRunState(data);
      const evs = await apiClient.fetchRunEvents(token, data.run_id);
      setEvents(evs);
      if (data.discover_results.length > 0) {
        setSelectedCandidate(data.discover_results[0].candidate_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Discover failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <div className="card">
        <h2 style={{ marginTop: 0 }}>Discover Ideas (U2)</h2>
        <p className="muted">
          Proposes project ideas fitted to your saved profile and gaps in the 1,782-card KB, debated
          by Ideator, Gap Analyst, and Skeptic.
        </p>
        {error && <div className="alert alert-error">{error}</div>}
        <form onSubmit={handleDiscover} className="row-gap">
          <input
            style={{ flex: 1, minWidth: 240 }}
            value={nicheWish}
            onChange={(e) => setNicheWish(e.target.value)}
            placeholder="Optional niche (e.g. devtools, Postgres CI, ai-agents)..."
          />
          <button className="primary" type="submit" disabled={loading}>
            {loading ? "Debating & Scoring..." : "Discover Ideas"}
          </button>
        </form>
      </div>

      {runState && (
        <LiveProgressPanel
          events={events}
          totalCostUsd={runState.total_cost_usd}
          tokensTotal={runState.tokens_total}
        />
      )}

      {runState && runState.discover_results.length > 0 && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Ranked Discover Results</h3>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {runState.discover_results.map((item, idx) => (
              <div
                key={item.candidate_id}
                style={{
                  padding: 12,
                  borderRadius: 8,
                  background: "var(--panel-2)",
                  border: "1px solid var(--border)",
                }}
              >
                <div className="row-between">
                  <div>
                    <strong>
                      #{idx + 1} {item.title}
                    </strong>{" "}
                    <span className="muted">({item.niche})</span>
                  </div>
                  <div className="row-gap">
                    <span className="badge badge-cache">
                      {item.verdict.verdict} · {item.verdict.score.toFixed(1)}
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        setSelectedCandidate(
                          selectedCandidate === item.candidate_id ? null : item.candidate_id,
                        )
                      }
                    >
                      {selectedCandidate === item.candidate_id ? "Hide Card" : "Inspect Verdict"}
                    </button>
                  </div>
                </div>
                <p style={{ margin: "6px 0 0" }}>{item.summary}</p>
                <p className="muted" style={{ margin: "4px 0 0" }}>
                  {item.short_reason}
                </p>
                {selectedCandidate === item.candidate_id && (
                  <div style={{ marginTop: 12 }}>
                    <VerdictCard
                      verdict={item.verdict}
                      evidenceItems={runState.evidence_items}
                    />
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
