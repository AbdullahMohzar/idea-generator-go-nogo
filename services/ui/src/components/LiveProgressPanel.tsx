import type { RunEvent } from "../types/api";

interface Props {
  events: RunEvent[];
  totalCostUsd: number;
  tokensTotal: number;
}

export function LiveProgressPanel({ events, totalCostUsd, tokensTotal }: Props) {
  if (events.length === 0) return null;

  return (
    <div className="card">
      <div className="row-between" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0 }}>Live Agent Progress (U3)</h3>
        <span className="muted">
          Tokens: <strong>{tokensTotal}</strong> · Spend:{" "}
          <strong>${totalCostUsd.toFixed(4)}</strong>
        </span>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        {events.map((ev, idx) => (
          <div
            key={`${ev.step}-${idx}`}
            className="row-between"
            style={{
              padding: "6px 10px",
              borderRadius: 8,
              background: "var(--panel-2)",
              fontSize: "0.86rem",
            }}
          >
            <div>
              <strong>{ev.agent}</strong> · <code>{ev.step}</code> — {ev.message}
            </div>
            <div className="row-gap">
              {ev.cache_hit && <span className="badge badge-cache">CACHE HIT</span>}
              <span className="muted">${ev.cost_usd.toFixed(4)}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
