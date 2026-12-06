import { motion } from "framer-motion";
import { HelpCircle, ShieldCheck, Wallet } from "lucide-react";
import { useState, type FormEvent } from "react";
import { apiClient } from "../api/client";
import type { DimensionName, RunEvent, RunState, WhatIfOption } from "../types/api";
import { LiveProgressPanel } from "./LiveProgressPanel";
import { VerdictCard } from "./VerdictCard";

interface Props {
  token: string;
  initialRun?: RunState | null;
}

const VALIDATE_PRESETS = [
  {
    id: "vague",
    label: "Vague Idea (triggers U5)",
    title: "DevTool Helper",
    text: "A developer tool for teams",
    hours: "",
    deep: false,
  },
  {
    id: "deep",
    label: "K8s Policy Visualizer (U4 Deep Search)",
    title: "Kubernetes Policy Diff Visualizer",
    text: "Visualizes Calico NetworkPolicy graphs and simulates egress blocks in CI pull requests before applying YAML.",
    hours: "140",
    deep: true,
  },
  {
    id: "pg",
    label: "Postgres Migration Guard (Standard)",
    title: "SchemaGuard CI for Postgres",
    text: "Detects breaking PostgreSQL schema migrations, table locks, and index drops automatically on every GitHub pull request.",
    hours: "130",
    deep: false,
  },
];

export function ValidateView({ token, initialRun = null }: Readonly<Props>) {
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [estHours, setEstHours] = useState("");
  const [deepSearch, setDeepSearch] = useState(false);
  const [runState, setRunState] = useState<RunState | null>(initialRun);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [answerText, setAnswerText] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function refreshEvents(runId: string) {
    const evs = await apiClient.fetchRunEvents(token, runId);
    setEvents(evs);
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const payload: {
        idea_title: string;
        idea_text: string;
        deep_search: boolean;
        estimated_hours?: number;
      } = {
        idea_title: title,
        idea_text: text,
        deep_search: deepSearch,
      };
      if (estHours.trim()) payload.estimated_hours = Number(estHours);
      const { data } = await apiClient.validate(token, payload);
      setRunState(data);
      await refreshEvents(data.run_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Validation failed");
    } finally {
      setLoading(false);
    }
  }

  async function handleClarify(e: FormEvent) {
    e.preventDefault();
    if (!runState || !answerText.trim()) return;
    setLoading(true);
    try {
      const { data } = await apiClient.answerClarification(token, runState.run_id, answerText);
      setRunState(data);
      setAnswerText("");
      await refreshEvents(data.run_id);
    } finally {
      setLoading(false);
    }
  }

  async function handleBudgetDecision(approved: boolean) {
    if (!runState) return;
    setLoading(true);
    try {
      const { data } = await apiClient.approveBudget(token, runState.run_id, approved);
      setRunState(data);
      await refreshEvents(data.run_id);
    } finally {
      setLoading(false);
    }
  }

  async function handleWhatIf(opt: WhatIfOption) {
    if (!runState?.idea_id) return;
    const { data } = await apiClient.whatIf(token, runState.idea_id, runState.run_id, opt);
    setRunState({ ...runState, verdict: data.simulated_verdict });
    await refreshEvents(runState.run_id);
  }

  async function handleChallenge(dimension: DimensionName, claim: string) {
    if (!runState?.idea_id) return;
    const { data } = await apiClient.challenge(token, runState.idea_id, {
      run_id: runState.run_id,
      dimension,
      claim_to_challenge: claim,
    });
    setRunState({ ...runState, verdict: data });
    await refreshEvents(runState.run_id);
  }

  return (
    <div>
      <div className="card">
        <div className="view-header">
          <div>
            <div className="eyebrow">M9 Parallel Validators + M11 Verdict</div>
            <h2 style={{ margin: 0 }}>Validate Your Idea (U4, U5, U6, U7, U8, U10)</h2>
          </div>
          <div className="row-gap">
            {VALIDATE_PRESETS.map((p) => (
              <button
                key={p.id}
                type="button"
                className="chip-btn"
                onClick={() => {
                  setTitle(p.title);
                  setText(p.text);
                  setEstHours(p.hours);
                  setDeepSearch(p.deep);
                }}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className="grid-2">
            <label>
              <span>Idea Title</span>
              <input
                required
                minLength={2}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Postgres Schema Drift Gate for CI"
              />
            </label>
            <label>
              <span>Optional Estimated Effort (hours)</span>
              <input
                type="number"
                min={1}
                value={estHours}
                onChange={(e) => setEstHours(e.target.value)}
                placeholder="Auto-estimated if blank"
              />
            </label>
          </div>
          <label>
            <span>Idea Description (who is it for, what pain does it solve?)</span>
            <textarea
              required
              minLength={5}
              rows={3}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Describe the target user and workflow..."
            />
          </label>
          <div className="row-between">
            <label className="inline-check">
              <input
                type="checkbox"
                checked={deepSearch}
                onChange={(e) => setDeepSearch(e.target.checked)}
              />
              <span>Enable expensive Deep Search (triggers U4 budget approval prompt)</span>
            </label>
            <button className="primary" type="submit" disabled={loading}>
              <ShieldCheck size={16} aria-hidden="true" />
              <span>{loading ? "Validating..." : "Run Validation"}</span>
            </button>
          </div>
        </form>
      </div>

      {runState?.status === "blocked" && (
        <div className="card alert alert-error">
          <strong>Blocked by M12 Guardrail:</strong> {runState.error}
        </div>
      )}

      {runState?.status === "waiting_for_answer" && runState.clarifying_question && (
        <motion.div
          className="card alert alert-warn"
          data-testid="clarifying-question-box"
          initial={{ opacity: 0, scale: 0.985 }}
          animate={{ opacity: 1, scale: 1 }}
        >
          <div className="row-gap" style={{ marginBottom: 6 }}>
            <HelpCircle size={17} aria-hidden="true" />
            <strong>Clarifying Question (U5):</strong>
          </div>
          <p style={{ margin: "0 0 10px" }}>{runState.clarifying_question}</p>
          <form onSubmit={handleClarify} className="row-gap">
            <input
              style={{ flex: 1 }}
              required
              minLength={5}
              value={answerText}
              onChange={(e) => setAnswerText(e.target.value)}
              placeholder="Answer here to continue..."
            />
            <button className="primary" type="submit" disabled={loading}>
              Submit Answer
            </button>
          </form>
        </motion.div>
      )}

      {runState?.status === "waiting_for_approval" && runState.approval_prompt && (
        <motion.div
          className="card alert alert-warn"
          data-testid="budget-approval-box"
          initial={{ opacity: 0, scale: 0.985 }}
          animate={{ opacity: 1, scale: 1 }}
        >
          <div className="row-gap" style={{ marginBottom: 6 }}>
            <Wallet size={17} aria-hidden="true" />
            <strong>Budget Approval Required (U4):</strong>
          </div>
          <p style={{ margin: "0 0 6px" }}>{runState.approval_prompt.reason}</p>
          <p style={{ margin: "0 0 10px" }}>
            Estimated projected cost:{" "}
            <strong className="mono-num">
              ${runState.approval_prompt.estimated_cost_usd.toFixed(4)}
            </strong>
          </p>
          <div className="row-gap">
            <button
              type="button"
              className="primary"
              disabled={loading}
              onClick={() => void handleBudgetDecision(true)}
            >
              Approve Deep Search
            </button>
            <button
              type="button"
              className="danger"
              disabled={loading}
              onClick={() => void handleBudgetDecision(false)}
            >
              Decline (Stay in Budget)
            </button>
          </div>
        </motion.div>
      )}

      {runState && (
        <LiveProgressPanel
          events={events}
          totalCostUsd={runState.total_cost_usd}
          tokensTotal={runState.tokens_total}
        />
      )}

      {runState?.verdict && (
        <VerdictCard
          verdict={runState.verdict}
          evidenceItems={runState.evidence_items}
          onWhatIf={handleWhatIf}
          onChallenge={handleChallenge}
        />
      )}
    </div>
  );
}
