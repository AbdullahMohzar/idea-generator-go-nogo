import { AnimatePresence, motion } from "framer-motion";
import { Compass, Sparkles } from "lucide-react";
import { useState, type FormEvent } from "react";
import { apiClient } from "../api/client";
import { expandPanel, fadeUpItem, staggerContainer } from "../motion/variants";
import type { RunEvent, RunState } from "../types/api";
import { LiveProgressPanel } from "./LiveProgressPanel";
import { VerdictCard } from "./VerdictCard";

interface Props {
  token: string;
}

const NICHE_CHIPS = ["devtools", "ai-agents", "fintech", "edtech", "security"];

export function DiscoverView({ token }: Readonly<Props>) {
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
        <div className="view-header">
          <div>
            <div className="eyebrow">M7 + M8 Ideation Debate</div>
            <h2 style={{ margin: 0 }}>Discover Ideas (U2)</h2>
          </div>
          <div className="row-gap">
            {NICHE_CHIPS.map((chip) => (
              <button
                key={chip}
                type="button"
                className={nicheWish === chip ? "chip-btn badge-cache" : "chip-btn"}
                onClick={() => setNicheWish(chip)}
              >
                {chip}
              </button>
            ))}
          </div>
        </div>
        <p className="muted" style={{ marginTop: 0 }}>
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
            <Compass size={16} aria-hidden="true" />
            <span>{loading ? "Debating & Scoring..." : "Discover Ideas"}</span>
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
          <div className="eyebrow">Validated Candidates</div>
          <div className="row-gap" style={{ marginBottom: 14 }}>
            <Sparkles size={17} aria-hidden="true" />
            <h3 style={{ margin: 0 }}>Ranked Discover Results</h3>
          </div>
          <motion.div
            style={{ display: "flex", flexDirection: "column", gap: 10 }}
            variants={staggerContainer}
            initial="hidden"
            animate="visible"
          >
            {runState.discover_results.map((item, idx) => (
              <motion.div
                key={item.candidate_id}
                className="card-subtle"
                variants={fadeUpItem}
              >
                <div className="row-between">
                  <div>
                    <strong>
                      #{idx + 1} {item.title}
                    </strong>{" "}
                    <span className="muted">({item.niche})</span>
                  </div>
                  <div className="row-gap">
                    <span className="badge badge-cache mono-num">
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
                <AnimatePresence>
                  {selectedCandidate === item.candidate_id && (
                    <motion.div
                      style={{ marginTop: 12, overflow: "hidden" }}
                      initial={expandPanel.initial}
                      animate={expandPanel.animate}
                      exit={expandPanel.exit}
                      transition={expandPanel.transition}
                    >
                      <VerdictCard
                        verdict={item.verdict}
                        evidenceItems={runState.evidence_items}
                      />
                    </motion.div>
                  )}
                </AnimatePresence>
              </motion.div>
            ))}
          </motion.div>
        </div>
      )}
    </div>
  );
}
