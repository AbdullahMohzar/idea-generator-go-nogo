import { motion } from "framer-motion";
import type { DimensionName } from "../types/api";

export interface RadarSeries {
  label: string;
  color: string;
  fill: string;
  values: Record<DimensionName, number>;
}

interface Props {
  series: RadarSeries[];
  size?: number;
}

const AXES: { key: DimensionName; shortLabel: string }[] = [
  { key: "demand_pain", shortLabel: "Demand" },
  { key: "competition", shortLabel: "Compet." },
  { key: "differentiation", shortLabel: "Differ." },
  { key: "feasibility", shortLabel: "Feasib." },
  { key: "risk", shortLabel: "Risk" },
  { key: "learning", shortLabel: "Learn." },
];

function polarPoint(cx: number, cy: number, radius: number, index: number, total: number) {
  const angle = -Math.PI / 2 + (index * 2 * Math.PI) / total;
  return {
    x: cx + radius * Math.cos(angle),
    y: cy + radius * Math.sin(angle),
  };
}

export function RadarChart({ series, size = 250 }: Readonly<Props>) {
  const cx = size / 2;
  const cy = size / 2;
  const maxR = size * 0.34;
  const rings = [1, 2, 3, 4, 5];

  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        role="img"
        aria-label="Six dimension score radar chart"
        data-testid="radar-chart"
      >
        {rings.map((level) => {
          const pts = AXES.map((_, idx) => {
            const p = polarPoint(cx, cy, (level / 5) * maxR, idx, AXES.length);
            return `${p.x.toFixed(1)},${p.y.toFixed(1)}`;
          }).join(" ");
          return (
            <polygon
              key={`ring-${level}`}
              points={pts}
              fill="none"
              stroke="var(--border)"
              strokeWidth={level === 5 ? 1.4 : 0.9}
              strokeDasharray={level === 5 ? undefined : "3 3"}
            />
          );
        })}

        {AXES.map((axis, idx) => {
          const outer = polarPoint(cx, cy, maxR, idx, AXES.length);
          const lbl = polarPoint(cx, cy, maxR + 24, idx, AXES.length);
          return (
            <g key={axis.key}>
              <line
                x1={cx}
                y1={cy}
                x2={outer.x}
                y2={outer.y}
                stroke="var(--border)"
                strokeWidth={1}
              />
              <text
                x={lbl.x}
                y={lbl.y}
                textAnchor="middle"
                dominantBaseline="central"
                fill="var(--muted)"
                fontSize={10.5}
                fontWeight={600}
              >
                {axis.shortLabel}
              </text>
            </g>
          );
        })}

        {series.map((s) => {
          const pts = AXES.map((axis, idx) => {
            const val = Math.max(0, Math.min(5, s.values[axis.key] ?? 0));
            const p = polarPoint(cx, cy, (val / 5) * maxR, idx, AXES.length);
            return `${p.x.toFixed(1)},${p.y.toFixed(1)}`;
          }).join(" ");

          return (
            <g key={s.label}>
              <motion.polygon
                points={pts}
                fill={s.fill}
                stroke={s.color}
                strokeWidth={2.2}
                initial={{ opacity: 0, scale: 0.72 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ duration: 0.45, ease: "easeOut" }}
                style={{ transformOrigin: `${cx}px ${cy}px` }}
              />
              {AXES.map((axis, idx) => {
                const val = Math.max(0, Math.min(5, s.values[axis.key] ?? 0));
                const p = polarPoint(cx, cy, (val / 5) * maxR, idx, AXES.length);
                return (
                  <circle key={`${s.label}-${axis.key}`} cx={p.x} cy={p.y} r={3.5} fill={s.color}>
                    <title>{`${s.label} — ${axis.key}: ${val.toFixed(1)}/5`}</title>
                  </circle>
                );
              })}
            </g>
          );
        })}
      </svg>

      {series.length > 1 && (
        <div className="row-gap" style={{ fontSize: "0.78rem" }}>
          {series.map((s) => (
            <span key={s.label} className="row-gap" style={{ gap: 5 }}>
              <span
                style={{
                  width: 10,
                  height: 10,
                  borderRadius: 999,
                  background: s.color,
                  display: "inline-block",
                }}
              />
              <span>{s.label}</span>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
