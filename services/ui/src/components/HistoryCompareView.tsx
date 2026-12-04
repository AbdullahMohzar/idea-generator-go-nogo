import { useEffect, useState } from "react";
import { apiClient } from "../api/client";
import type { IdeaComparisonResponse, IdeaSummary, IdeaVersionDetail } from "../types/api";

interface Props {
  token: string;
}

export function HistoryCompareView({ token }: Props) {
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

  return (
    <div>
      <div className="card">
        <div className="row-between" style={{ marginBottom: 12 }}>
          <h2 style={{ margin: 0 }}>Idea History &amp; Versions (U9)</h2>
          <button type="button" onClick={() => void loadIdeas()}>
            Refresh
          </button>
        </div>
        {error && <div className="alert alert-error">{error}</div>}
        {ideas.length === 0 ? (
          <p className="muted">No saved ideas yet. Run Validate to create your first idea.</p>
        ) : (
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
                  <td>v{item.latest_version}</td>
                  <td>{item.latest_verdict ?? "—"}</td>
                  <td>{item.latest_score !== null ? item.latest_score.toFixed(1) : "—"}</td>
                  <td>
                    <button type="button" onClick={() => void handleInspectVersions(item.id)}>
                      View Versions
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {versions.length > 0 && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Stored Versions</h3>
          {versions.map((v) => (
            <div key={v.id} style={{ padding: "6px 0", borderBottom: "1px solid var(--border)" }}>
              <strong>v{v.version}</strong> · <code>{v.text_hash}</code> — {v.text}
            </div>
          ))}
        </div>
      )}

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Compare Two Ideas Across Six Dimensions (U9)</h3>
        <div className="row-gap" style={{ marginBottom: 12 }}>
          <select value={ideaA} onChange={(e) => setIdeaA(e.target.value)}>
            <option value="">Select Idea A</option>
            {ideas.map((i) => (
              <option key={i.id} value={i.id}>
                {i.title}
              </option>
            ))}
          </select>
          <select value={ideaB} onChange={(e) => setIdeaB(e.target.value)}>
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
            Compare Ideas
          </button>
        </div>

        {comparison && (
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
                  <td>{d.idea_a_score !== null ? d.idea_a_score.toFixed(1) : "—"}</td>
                  <td>{d.idea_b_score !== null ? d.idea_b_score.toFixed(1) : "—"}</td>
                  <td>{d.delta !== null ? d.delta.toFixed(1) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
