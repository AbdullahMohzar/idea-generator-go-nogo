import { motion } from "framer-motion";
import { Activity, CheckCircle2, Zap } from "lucide-react";
import type { RunEvent } from "../types/api";

interface Props {
  events: RunEvent[];
  totalCostUsd: number;
  tokensTotal: number;
}

const PIPELINE_STAGES = [
  { id: "intake", label: "1. Intake" },
  { id: "evidence", label: "2. Evidence" },
  { id: "validators", label: "3. 4x Scorers" },
  { id: "critic", label: "4. M12 Critic" },
  { id: "verdict", label: "5. M11 Verdict" },
];

export function LiveProgressPanel({
  events,
  totalCostUsd,
  tokensTotal,
}: Readonly<Props>) {
  if (events.length === 0) return null;

  const joined = events.map((e) => `${e.agent} ${e.step}`.toLowerCase()).join(" ");

  return (
    <motion.div
      className="card"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25 }}
    >
      <div className="row-between" style={{ marginBottom: 12 }}>
        <div className="row-gap">
          <Activity size={17} aria-hidden="true" />
          <h3 style={{ margin: 0 }}>Live Agent Progress (U3)</h3>
        </div>
        <div className="row-gap">
          <span className="badge badge-cache">Tokens: {tokensTotal}</span>
          <span className="badge badge-cache">Spend: ${totalCostUsd.toFixed(4)}</span>
        </div>
      </div>

      <div className="stepper">
        {PIPELINE_STAGES.map((stage, idx) => {
          const hit = joined.includes(stage.id) || events.length > idx;
          return (
            <div key={stage.id} className={hit ? "stepper-item done" : "stepper-item"}>
              <CheckCircle2 size={13} aria-hidden="true" />
              <span>{stage.label}</span>
            </div>
          );
        })}
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        {events.map((ev, seq) => (
          <motion.div
            key={`${ev.step}-${ev.agent}-${ev.ts ?? seq}`}
            className="card-subtle row-between"
            style={{ padding: "8px 12px", fontSize: "0.86rem" }}
            initial={{ opacity: 0, x: -8 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.2 }}
          >
            <div>
              <strong>{ev.agent}</strong> · <code>{ev.step}</code> — {ev.message}
            </div>
            <div className="row-gap">
              {ev.cache_hit && (
                <span className="badge badge-cache">
                  <Zap size={11} aria-hidden="true" />
                  <span>CACHE HIT</span>
                </span>
              )}
              <span className="muted">${ev.cost_usd.toFixed(4)}</span>
            </div>
          </motion.div>
        ))}
      </div>
    </motion.div>
  );
}
