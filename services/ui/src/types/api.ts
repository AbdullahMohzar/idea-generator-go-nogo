export type GoalType = "startup" | "portfolio" | "course_project";
export type ComputeTier = "laptop" | "free_gpu" | "paid";
export type DimensionName =
  | "demand_pain"
  | "competition"
  | "differentiation"
  | "feasibility"
  | "risk"
  | "learning";

export type VerdictLabel = "GO" | "PIVOT" | "NO-GO" | "INSUFFICIENT_EVIDENCE";
export type StabilityLabel = "STABLE" | "BORDERLINE";
export type GateStatus = "pass" | "fail";

export interface StudentProfile {
  user_id: string;
  skills: string[];
  hours_per_week: number;
  weeks_available: number;
  team_size: number;
  compute: ComputeTier;
  goal: GoalType;
  interests: string[];
  profile_version: number;
}

export interface StudentProfileUpdate {
  skills?: string[];
  hours_per_week?: number;
  weeks_available?: number;
  team_size?: number;
  compute?: ComputeTier;
  goal?: GoalType;
  interests?: string[];
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: { id: string; email: string; created_at: string };
  profile: StudentProfile;
}

export interface DimensionScore {
  dimension: DimensionName;
  score: number;
  confidence: number;
  evidence_ids: string[];
  features: Record<string, string | number | boolean>;
  reason: string;
  rubric_version: string;
  model: string;
}

export interface GateDetail {
  status: GateStatus;
  reason: string;
}

export interface GatesReport {
  evidence: GateDetail;
  feasibility: GateDetail;
  risk: GateDetail;
  duplicate: GateDetail;
}

export interface SensitivityFlip {
  perturbation: string;
  original_verdict: VerdictLabel;
  new_verdict: VerdictLabel;
  new_score: number;
}

export interface WhatIfOption {
  change: string;
  dimension: DimensionName | null;
  target_score: number | null;
  new_score: number;
  new_verdict: VerdictLabel;
  new_stability: StabilityLabel;
}

export interface VerdictResult {
  idea_id: string;
  version: number;
  run_id: string;
  verdict: VerdictLabel;
  stability: StabilityLabel;
  score: number;
  confidence: number;
  gates: GatesReport;
  weights: Record<string, number>;
  thresholds: Record<string, number>;
  scores: DimensionScore[];
  weakest_dimension: DimensionName | null;
  reason: string;
  what_would_make_go: WhatIfOption[];
  sensitivity: { runs: number; flipped: number; flips: SensitivityFlip[] };
  versions: { engine: string; rubrics: string; profile_weights: string };
}

export interface WhatIfResponse {
  base_verdict: VerdictResult;
  simulated_verdict: VerdictResult;
  options: WhatIfOption[];
}

export interface EvidenceItem {
  evidence_id: string;
  card_id: string;
  quote: string;
  source: string;
  url: string;
}

export interface ApprovalPrompt {
  action: string;
  estimated_cost_usd: number;
  reason: string;
}

export interface RankedDiscoverItem {
  candidate_id: string;
  title: string;
  summary: string;
  niche: string;
  verdict: VerdictResult;
  short_reason: string;
}

export interface RunState {
  run_id: string;
  workflow: string;
  status: string;
  current_step: string;
  idea_id: string | null;
  idea_title: string | null;
  clarifying_question: string | null;
  approval_prompt: ApprovalPrompt | null;
  evidence_items: EvidenceItem[];
  verdict: VerdictResult | null;
  discover_results: RankedDiscoverItem[];
  total_cost_usd: number;
  tokens_total: number;
  error: string | null;
}

export interface RunEvent {
  run_id: string;
  status: string;
  agent: string;
  step: string;
  message: string;
  cost_usd: number;
  tokens_total: number;
  cache_hit: boolean;
  ts: string;
}

export interface IdeaSummary {
  id: string;
  user_id: string;
  title: string;
  source: string;
  latest_version: number;
  latest_verdict: string | null;
  latest_score: number | null;
  created_at: string;
}

export interface IdeaVersionDetail {
  id: string;
  idea_id: string;
  version: number;
  text: string;
  text_hash: string;
  created_at: string;
}

export interface IdeaComparisonResponse {
  idea_a_id: string;
  idea_a_title: string;
  idea_a_verdict: string | null;
  idea_a_score: number | null;
  idea_b_id: string;
  idea_b_title: string;
  idea_b_verdict: string | null;
  idea_b_score: number | null;
  dimensions: {
    dimension: DimensionName;
    idea_a_score: number | null;
    idea_b_score: number | null;
    delta: number | null;
  }[];
}

export interface DashboardSummary {
  total_runs: number;
  total_steps: number;
  total_cost_usd: number;
  cost_per_verdict: number;
  cache_hit_rate: number;
  fallback_count: number;
  approvals: number;
  blocked_injections: number;
  avg_latency_ms_by_agent: Record<string, number>;
  recent_runs: {
    run_id: string;
    steps: number;
    total_cost_usd: number;
    total_latency_ms: number;
    cache_hits: number;
    errors: number;
  }[];
}

export interface DriftReport {
  generated_at: string;
  total_cards: number;
  sources_active: number;
  niche_count: number;
  data_age_hours: number | null;
  freshness_ok: boolean;
  distribution_shift_tvd: number;
  drift_detected: boolean;
  notes: string[];
}

export interface TraceRecord {
  run_id: string;
  step_id: number;
  agent: string;
  kind: string;
  tool: string | null;
  output: string;
  cost_usd: number;
  latency_ms: number;
  model: string | null;
  cache_hit: boolean;
  error: string | null;
  ts: string;
}
