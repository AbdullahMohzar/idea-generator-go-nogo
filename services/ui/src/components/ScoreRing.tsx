import { motion } from "framer-motion";
import type { VerdictLabel } from "../types/api";

interface Props {
  score: number;
  verdict: VerdictLabel;
  size?: number;
}

function strokeForVerdict(verdict: VerdictLabel): string {
  if (verdict === "GO") return "#10b981";
  if (verdict === "PIVOT") return "#f59e0b";
  if (verdict === "NO-GO") return "#ef4444";
  return "#94a3b8";
}

export function ScoreRing({ score, verdict, size = 104 }: Readonly<Props>) {
  const strokeWidth = 9;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const clamped = Math.max(0, Math.min(100, score));
  const offset = circumference * (1 - clamped / 100);
  const color = strokeForVerdict(verdict);

  return (
    <div
      data-testid="score-ring"
      style={{
        position: "relative",
        width: size,
        height: size,
        display: "grid",
        placeItems: "center",
        flexShrink: 0,
      }}
    >
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        role="img"
        aria-label={`Score ${score.toFixed(1)} out of 100 (${verdict})`}
      >
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="var(--border)"
          strokeWidth={strokeWidth}
        />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          initial={{ strokeDashoffset: circumference }}
          animate={{ strokeDashoffset: offset }}
          transition={{ duration: 0.85, ease: "easeOut" }}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
        />
      </svg>
      <div style={{ position: "absolute", textAlign: "center", lineHeight: 1.05 }}>
        <div
          style={{
            fontFamily: '"Space Grotesk", sans-serif',
            fontSize: "1.35rem",
            fontWeight: 700,
          }}
        >
          {score.toFixed(1)}
        </div>
        <div className="muted" style={{ fontSize: "0.72rem" }}>
          / 100
        </div>
      </div>
    </div>
  );
}
