import { useState } from "react";
import type {
  DimensionName,
  EvidenceItem,
  VerdictLabel,
  VerdictResult,
  WhatIfOption,
} from "../types/api";

interface Props {
  verdict: VerdictResult;
  evidenceItems?: EvidenceItem[];
  onWhatIf?: (opt: WhatIfOption) => Promise<void>;
  onChallenge?: (dimension: DimensionName, claim: string) => Promise<void>;
}

function verdictBadgeClass(label: VerdictLabel): string {
  if (label === "GO") return "badge badge-go";
  if (label === "PIVOT") return "badge badge-pivot";
  if (label === "NO-GO") return "badge badge-nogo";
  return "badge badge-insufficient";
}

export function VerdictCard({ verdict, evidenceItems = [], onWhatIf, onChallenge }: Props) {
  const [challengeDim, setChallengeDim] = useState<DimensionName | null>(null);
  const [challengeClaim, setChallengeClaim] = useState("");
  const [busy, setBusy] = useState(false);

  const evidenceMap = new Map(evidenceItems.map((e) => [e.evidence_id, e]));

  async function submitChallenge(dim: DimensionName) {
    if (!onChallenge || !challengeClaim.trim()) return;
    setBusy(true);
    try {
      await onChallenge(dim, challengeClaim.trim());
      setChallengeDim(null);
      setChallengeClaim("");
    } finally {
      setBusy(false);
    }
  }

  async function applyWhatIf(opt: WhatIfOption) {
    if (!onWhatIf) return;
    setBusy(true);
    try {
      await onWhatIf(opt);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card" data-testid="verdict-card">
      <div className="row-between" style={{ marginBottom: 12 }}>
        <div className="row-gap">
          <span className={verdictBadgeClass(verdict.verdict)}>{verdict.verdict}</span>
          {verdict.stability === "BORDERLINE" ? (
            <span className="badge badge-borderline">
              BORDERLINE ({verdict.sensitivity.flipped}/{verdict.sensitivity.runs} flips)
            </span>
          ) : (
            <span className="badge badge-cache">STABLE</span>
          )}
          <span className="muted">Version {verdict.version}</span>
        </div>
        <div>
          <strong>Score: {verdict.score.toFixed(1)} / 100</strong> · Confidence:{" "}
          <strong>{(verdict.confidence * 100).toFixed(0)}%</strong>
        </div>
      </div>

      {verdict.verdict === "INSUFFICIENT_EVIDENCE" ? (
        <div className="alert alert-warn" data-testid="insufficient-evidence-banner">
          <strong>Insufficient Evidence (U10):</strong> {verdict.reason} The system abstained
          instead of guessing.
        </div>
      ) : (
        <p style={{ marginTop: 0 }}>{verdict.reason}</p>
      )}

      {verdict.stability === "BORDERLINE" && verdict.sensitivity.flips.length > 0 && (
        <div className="alert alert-warn">
          <strong>Sensitivity Flip Warning:</strong> Verdict changes under{" "}
          {verdict.sensitivity.flips
            .slice(0, 3)
            .map((f) => `${f.perturbation} -> ${f.new_verdict} (${f.new_score})`)
            .join("; ")}
        </div>
      )}

      <h4>Hard Gates</h4>
      <div className="grid-4" style={{ marginBottom: 16 }}>
        {Object.entries(verdict.gates).map(([gateName, gate]) => (
          <div key={gateName} className="card" style={{ margin: 0, padding: 10 }}>
            <div className="row-between">
              <strong style={{ textTransform: "capitalize" }}>{gateName}</strong>
              <span className={gate.status === "pass" ? "badge badge-go" : "badge badge-nogo"}>
                {gate.status.toUpperCase()}
              </span>
            </div>
            <p className="muted" style={{ margin: "6px 0 0" }}>
              {gate.reason}
            </p>
          </div>
        ))}
      </div>

      <h4>Six Scored Dimensions (with Evidence &amp; Challenge)</h4>
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {verdict.scores.map((dim) => {
          const weight = verdict.weights[dim.dimension] ?? 0;
          return (
            <div
              key={dim.dimension}
              style={{
                padding: 12,
                borderRadius: 8,
                background: "var(--panel-2)",
                border: "1px solid var(--border)",
              }}
            >
              <div className="row-between">
                <div>
                  <strong>{dim.dimension}</strong>{" "}
                  <span className="muted">
                    (weight {weight}%, conf {(dim.confidence * 100).toFixed(0)}%, {dim.model})
                  </span>
                </div>
                <div className="row-gap">
                  <strong>{dim.score.toFixed(1)} / 5.0</strong>
                  {onChallenge && (
                    <button
                      type="button"
                      onClick={() => {
                        setChallengeDim(dim.dimension);
                        setChallengeClaim(dim.reason);
                      }}
                    >
                      Challenge
                    </button>
                  )}
                </div>
              </div>
              <div className="bar-track">
                <div className="bar-fill" style={{ width: `${(dim.score / 5) * 100}%` }} />
              </div>
              <p style={{ margin: "4px 0" }}>{dim.reason}</p>
              <div className="row-gap">
                {dim.evidence_ids.length === 0 ? (
                  <span className="muted">No evidence cited</span>
                ) : (
                  dim.evidence_ids.map((eid) => {
                    const ev = evidenceMap.get(eid);
                    return ev ? (
                      <a
                        key={eid}
                        href={ev.url}
                        target="_blank"
                        rel="noreferrer"
                        className="badge badge-cache"
                        title={ev.quote}
                      >
                        [{eid}] ({ev.source})
                      </a>
                    ) : (
                      <span key={eid} className="badge badge-cache">
                        [{eid}]
                      </span>
                    );
                  })
                )}
              </div>

              {challengeDim === dim.dimension && (
                <div className="row-gap" style={{ marginTop: 10 }}>
                  <input
                    style={{ flex: 1 }}
                    value={challengeClaim}
                    onChange={(e) => setChallengeClaim(e.target.value)}
                    placeholder="Enter claim or objection to verify against M6 evidence..."
                  />
                  <button
                    type="button"
                    className="primary"
                    disabled={busy}
                    onClick={() => void submitChallenge(dim.dimension)}
                  >
                    Verify Claim
                  </button>
                  <button type="button" onClick={() => setChallengeDim(null)}>
                    Cancel
                  </button>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {verdict.what_would_make_go.length > 0 && (
        <div style={{ marginTop: 16 }}>
          <h4>What Would Make This GO? (U7)</h4>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {verdict.what_would_make_go.map((opt, idx) => (
              <div
                key={idx}
                className="row-between"
                style={{
                  padding: 10,
                  borderRadius: 8,
                  background: "var(--panel-2)",
                  border: "1px solid var(--border)",
                }}
              >
                <div>
                  {opt.change} →{" "}
                  <strong>
                    {opt.new_verdict} ({opt.new_score.toFixed(1)}, {opt.new_stability})
                  </strong>
                </div>
                {onWhatIf && opt.dimension && opt.target_score !== null && (
                  <button
                    type="button"
                    className="primary"
                    disabled={busy}
                    onClick={() => void applyWhatIf(opt)}
                  >
                    Apply (Version {verdict.version + 1})
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
