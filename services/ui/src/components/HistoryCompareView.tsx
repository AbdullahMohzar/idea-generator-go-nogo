import { GitCompare, RefreshCw } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { apiClient } from "../api/client";
import type {
  DimensionName,
  IdeaComparisonResponse,
  IdeaSummary,
  IdeaVersionDetail,
} from "../types/api";
import { RadarChart } from "./RadarChart";

interface Props {
  token: string;
}

function deltaBadgeClass(delta: number | null): string {
  if (delta === null || Math.abs(delta) < 0.05) return "badge badge-cache";
  return delta > 0 ? "badge badge-go" : "badge badge-pivot";
}

export function HistoryCompareView({ token }: Readonly<Props>) {
  const [ideas, setIdeas] = useState<IdeaSummary[]>([]);
  const [ideaA, setIdeaA] = useState("");
  const [ideaB, setIdeaB] = useState("");
  const [comparison, setComparison] = useState<IdeaComparisonResponse | null>(null);
  const [versions, setVersions] = useState<IdeaVersionDetail[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void loadIdeas();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  async function loadIdeas() {
    setError(null);
    try {
      const { data } = await apiClient.listIdeas(token);
      setIdeas(data);
      if (data.length >= 2) {
        setIdeaA(data[0].id);
        setIdeaB(data[1].id);
      } else if (data.length === 1) {
        setIdeaA(data[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load history");
    }
  }

  async function handleCompare() {
    if (!ideaA || !ideaB) return;
    setError(null);
    try {
      const { data } = await apiClient.compareIdeas(token, ideaA, ideaB);
      setComparison(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Comparison failed");
    }
  }

  async function handleInspectVersions(ideaId: string) {
    const { data } = await apiClient.listVersions(token, ideaId);
    setVersions(data);
  }

  const compareSeries = useMemo(() => {
    if (!comparison) return [];
    const valuesA = {} as Record<DimensionName, number>;
    const valuesB = {} as Record<DimensionName, number>;
    for (const d of comparison.dimensions) {
      valuesA[d.dimension] = d.idea_a_score ?? 0;
      valuesB[d.dimension] = d.idea_b_score ?? 0;
    }
    return [
      {
        label: comparison.idea_a_title,
        color: "#60a5fa",
        fill: "rgba(96, 165, 250, 0.24)",
        values: valuesA,
      },
      {
        label: comparison.idea_b_title,
        color: "#34d399",
        fill: "rgba(52, 211, 153, 0.20)",
        values: valuesB,
      },
    ];
  }, [comparison]);

  return (
    <div>
      <div className="card">
        <div className="view-header">
          <div>
            <div className="eyebrow">M2 Postgres Persistence</div>
            <h2 style={{ margin: 0 }}>Idea History &amp; Versions (U9)</h2>
          </div>
          <button type="button" onClick={() => void loadIdeas()}>
            <RefreshCw size={14} aria-hidden="true" />
            <span>Refresh</span>
          </button>
        </div>
        {error && <div className="alert alert-error">{error}</div>}
        {ideas.length === 0 ? (
          <p className="muted">No saved ideas yet. Run Validate to create your first idea.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Source</th>
                  <th>Latest Version</th>
                  <th>Verdict</th>
                  <th>Score</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {ideas.map((item) => (
                  <tr key={item.id}>
                    <td>{item.title}</td>
                    <td>{item.source}</td>
                    <td className="mono-num">v{item.latest_version}</td>
                    <td>{item.latest_verdict ?? "—"}</td>
                    <td className="mono-num">
                      {item.latest_score !== null ? item.latest_score.toFixed(1) : "—"}
                    </td>
                    <td>
                      <button type="button" onClick={() => void handleInspectVersions(item.id)}>
                        View Versions
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {versions.length > 0 && (
        <div className="card">
          <div className="eyebrow">Version Audit Trail</div>
          <h3 style={{ marginTop: 0 }}>Stored Versions</h3>
          {versions.map((v) => (
            <div key={v.id} style={{ padding: "9px 0", borderBottom: "1px solid var(--border)" }}>
              <strong className="mono-num">v{v.version}</strong> · <code>{v.text_hash}</code> —{" "}
              {v.text}
            </div>
          ))}
        </div>
      )}

      <div className="card">
        <div className="eyebrow">Multi-Dimensional Benchmark</div>
        <h3 style={{ marginTop: 0 }}>Compare Two Ideas Across Six Dimensions (U9)</h3>
        <div className="row-gap" style={{ marginBottom: 16 }}>
          <select value={ideaA} onChange={(e) => setIdeaA(e.target.value)} style={{ flex: 1 }}>
            <option value="">Select Idea A</option>
            {ideas.map((i) => (
              <option key={i.id} value={i.id}>
                {i.title}
              </option>
            ))}
          </select>
          <select value={ideaB} onChange={(e) => setIdeaB(e.target.value)} style={{ flex: 1 }}>
            <option value="">Select Idea B</option>
            {ideas.map((i) => (
              <option key={i.id} value={i.id}>
                {i.title}
              </option>
            ))}
          </select>
          <button
            type="button"
            className="primary"
            disabled={!ideaA || !ideaB}
            onClick={() => void handleCompare()}
          >
            <GitCompare size={15} aria-hidden="true" />
            <span>Compare Ideas</span>
          </button>
        </div>

        {comparison && (
          <div className="grid-2" style={{ alignItems: "center" }}>
            <div className="card-subtle" style={{ display: "flex", justifyContent: "center" }}>
              <RadarChart series={compareSeries} size={265} />
            </div>

            <div className="table-wrap">
              <table data-testid="compare-table">
                <thead>
                  <tr>
                    <th>Dimension</th>
                    <th>
                      {comparison.idea_a_title} ({comparison.idea_a_verdict ?? "N/A"})
                    </th>
                    <th>
                      {comparison.idea_b_title} ({comparison.idea_b_verdict ?? "N/A"})
                    </th>
                    <th>Delta (A - B)</th>
                  </tr>
                </thead>
                <tbody>
                  {comparison.dimensions.map((d) => (
                    <tr key={d.dimension}>
                      <td>{d.dimension}</td>
                      <td className="mono-num">
                        {d.idea_a_score !== null ? d.idea_a_score.toFixed(1) : "—"}
                      </td>
                      <td className="mono-num">
                        {d.idea_b_score !== null ? d.idea_b_score.toFixed(1) : "—"}
                      </td>
                      <td>
                        <span className={`${deltaBadgeClass(d.delta)} mono-num`}>
                          {d.delta !== null ? d.delta.toFixed(1) : "—"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
