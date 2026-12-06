import { AnimatePresence, motion } from "framer-motion";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ExternalLink,
  ShieldAlert,
  Sparkles,
  XCircle,
} from "lucide-react";
import { useMemo, useState } from "react";
import { expandPanel, fadeUpItem, staggerContainer } from "../motion/variants";
import type {
  DimensionName,
  EvidenceItem,
  VerdictLabel,
  VerdictResult,
  WhatIfOption,
} from "../types/api";
import { RadarChart } from "./RadarChart";
import { ScoreRing } from "./ScoreRing";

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

export function VerdictCard({
  verdict,
  evidenceItems = [],
  onWhatIf,
  onChallenge,
}: Readonly<Props>) {
  const [challengeDim, setChallengeDim] = useState<DimensionName | null>(null);
  const [challengeClaim, setChallengeClaim] = useState("");
  const [busy, setBusy] = useState(false);

  const evidenceMap = useMemo(
    () => new Map(evidenceItems.map((e) => [e.evidence_id, e])),
    [evidenceItems],
  );

  const radarValues = useMemo(() => {
    const map = {} as Record<DimensionName, number>;
    for (const item of verdict.scores) {
      map[item.dimension] = item.score;
    }
    return map;
  }, [verdict.scores]);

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
    <motion.div
      className="card"
      data-testid="verdict-card"
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
    >
      <div className="row-between" style={{ marginBottom: 16 }}>
        <div className="row-gap" style={{ gap: 18 }}>
          <ScoreRing score={verdict.score} verdict={verdict.verdict} />
          <div>
            <div className="eyebrow">Deterministic M11 Verdict</div>
            <div className="row-gap" style={{ marginBottom: 8 }}>
              <span className={verdictBadgeClass(verdict.verdict)} style={{ fontSize: "0.95rem" }}>
                {verdict.verdict}
              </span>
              {verdict.stability === "BORDERLINE" ? (
                <span className="badge badge-borderline">
                  <AlertTriangle size={13} aria-hidden="true" />
                  <span>
                    BORDERLINE ({verdict.sensitivity.flipped}/{verdict.sensitivity.runs} flips)
                  </span>
                </span>
              ) : (
                <span className="badge badge-cache">
                  <CheckCircle2 size={13} aria-hidden="true" />
                  <span>STABLE</span>
                </span>
              )}
              <span className="badge badge-cache">Version {verdict.version}</span>
            </div>
            <div className="muted mono-num">
              Score: <strong>{verdict.score.toFixed(1)} / 100</strong> · Confidence:{" "}
              <strong>{(verdict.confidence * 100).toFixed(0)}%</strong> · Engine{" "}
              <code>{verdict.versions.engine}</code>
            </div>
          </div>
        </div>
      </div>

      {verdict.verdict === "INSUFFICIENT_EVIDENCE" ? (
        <div className="alert alert-warn" data-testid="insufficient-evidence-banner">
          <strong>Insufficient Evidence (U10):</strong> {verdict.reason} The system abstained
          instead of guessing.
        </div>
      ) : (
        <p style={{ marginTop: 0, marginBottom: 16, fontSize: "0.95rem", lineHeight: 1.55 }}>
          {verdict.reason}
        </p>
      )}

      {verdict.stability === "BORDERLINE" && verdict.sensitivity.flips.length > 0 && (
        <motion.div
          className="alert alert-warn"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
        >
          <strong>Sensitivity Flip Warning:</strong> Verdict changes under{" "}
          {verdict.sensitivity.flips
            .slice(0, 3)
            .map((f) => `${f.perturbation} -> ${f.new_verdict} (${f.new_score})`)
            .join("; ")}
        </motion.div>
      )}

      <div className="grid-2" style={{ alignItems: "center", marginBottom: 20 }}>
        <div className="card-subtle" style={{ display: "flex", justifyContent: "center" }}>
          <RadarChart
            series={[
              {
                label: `v${verdict.version}`,
                color: "var(--accent-bright)",
                fill: "rgba(96, 165, 250, 0.24)",
                values: radarValues,
              },
            ]}
          />
        </div>

        <div>
          <div className="eyebrow">Safety &amp; Constraint Checks</div>
          <h4 style={{ marginTop: 0, marginBottom: 10 }}>Hard Gates</h4>
          <motion.div
            className="grid-2"
            style={{ gap: 10 }}
            variants={staggerContainer}
            initial="hidden"
            animate="visible"
          >
            {Object.entries(verdict.gates).map(([gateName, gate]) => {
              const passed = gate.status === "pass";
              return (
                <motion.div
                  key={gateName}
                  className="card-subtle"
                  style={{ padding: 11 }}
                  variants={fadeUpItem}
                >
                  <div className="row-between">
                    <strong style={{ textTransform: "capitalize" }}>{gateName}</strong>
                    <span className={passed ? "badge badge-go" : "badge badge-nogo"}>
                      {passed ? (
                        <CheckCircle2 size={12} aria-hidden="true" />
                      ) : (
                        <XCircle size={12} aria-hidden="true" />
                      )}
                      <span>{gate.status.toUpperCase()}</span>
                    </span>
                  </div>
                  <p className="muted" style={{ margin: "6px 0 0", fontSize: "0.8rem" }}>
                    {gate.reason}
                  </p>
                </motion.div>
              );
            })}
          </motion.div>
        </div>
      </div>

      <div className="eyebrow">Rubric Evaluation</div>
      <h4 style={{ marginTop: 0, marginBottom: 10 }}>
        Six Scored Dimensions (with Evidence &amp; Challenge)
      </h4>
      <motion.div
        style={{ display: "flex", flexDirection: "column", gap: 10 }}
        variants={staggerContainer}
        initial="hidden"
        animate="visible"
      >
        {verdict.scores.map((dim, idx) => {
          const weight = verdict.weights[dim.dimension] ?? 0;
          return (
            <motion.div
              key={dim.dimension}
              className="card-subtle"
              variants={fadeUpItem}
            >
              <div className="row-between">
                <div>
                  <strong>{dim.dimension}</strong>{" "}
                  <span className="muted mono-num">
                    (weight {weight}%, conf {(dim.confidence * 100).toFixed(0)}%, {dim.model})
                  </span>
                </div>
                <div className="row-gap">
                  <strong className="mono-num">{dim.score.toFixed(1)} / 5.0</strong>
                  {onChallenge && (
                    <button
                      type="button"
                      onClick={() => {
                        setChallengeDim(dim.dimension);
                        setChallengeClaim(dim.reason);
                      }}
                    >
                      <ShieldAlert size={14} aria-hidden="true" />
                      <span>Challenge</span>
                    </button>
                  )}
                </div>
              </div>
              <div className="bar-track">
                <motion.div
                  className="bar-fill"
                  initial={{ width: 0 }}
                  animate={{ width: `${(dim.score / 5) * 100}%` }}
                  transition={{ duration: 0.55, delay: idx * 0.05, ease: [0.22, 1, 0.36, 1] }}
                />
              </div>
              <p style={{ margin: "4px 0 8px", lineHeight: 1.5 }}>{dim.reason}</p>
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
                        <span>
                          [{eid}] ({ev.source})
                        </span>
                        <ExternalLink size={11} aria-hidden="true" />
                      </a>
                    ) : (
                      <span key={eid} className="badge badge-cache">
                        [{eid}]
                      </span>
                    );
                  })
                )}
              </div>

              <AnimatePresence>
                {challengeDim === dim.dimension && (
                  <motion.div
                    className="row-gap"
                    style={{ marginTop: 10, overflow: "hidden" }}
                    initial={expandPanel.initial}
                    animate={expandPanel.animate}
                    exit={expandPanel.exit}
                    transition={expandPanel.transition}
                  >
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
                  </motion.div>
                )}
              </AnimatePresence>
            </motion.div>
          );
        })}
      </motion.div>

      {verdict.what_would_make_go.length > 0 && (
        <div style={{ marginTop: 20 }}>
          <div className="eyebrow">Actionable Simulation</div>
          <h4 style={{ marginTop: 0, marginBottom: 10 }}>What Would Make This GO? (U7)</h4>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {verdict.what_would_make_go.map((opt) => (
              <div
                key={`${opt.dimension ?? "opt"}-${opt.change}-${opt.new_score}`}
                className="card-subtle row-between"
              >
                <div className="row-gap">
                  <Sparkles size={15} aria-hidden="true" />
                  <span>{opt.change}</span>
                  <ArrowRight size={14} aria-hidden="true" />
                  <strong className="mono-num">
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
    </motion.div>
  );
}
