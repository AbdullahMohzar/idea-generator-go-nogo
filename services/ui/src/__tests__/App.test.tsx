import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { HistoryCompareView } from "../components/HistoryCompareView";
import { Navbar } from "../components/Navbar";
import { ProfileView } from "../components/ProfileView";
import { ThemeSwitcher } from "../components/ThemeSwitcher";
import { ValidateView } from "../components/ValidateView";
import { VerdictCard } from "../components/VerdictCard";
import { ThemeProvider } from "../theme/ThemeContext";
import type { DimensionName, RunState, StudentProfile, VerdictResult } from "../types/api";

const ALL_DIMS: DimensionName[] = [
  "demand_pain",
  "competition",
  "differentiation",
  "feasibility",
  "risk",
  "learning",
];

function makeVerdict(overrides: Partial<VerdictResult> = {}): VerdictResult {
  const passGate = { status: "pass" as const, reason: "ok" };
  return {
    idea_id: "idea_1",
    version: 1,
    run_id: "run_1",
    verdict: "GO",
    stability: "BORDERLINE",
    score: 70.5,
    confidence: 0.84,
    gates: {
      evidence: passGate,
      feasibility: passGate,
      risk: passGate,
      duplicate: passGate,
    },
    weights: {
      demand_pain: 15,
      competition: 15,
      differentiation: 15,
      feasibility: 25,
      risk: 10,
      learning: 20,
    },
    thresholds: { T_go: 70, T_no: 50, floor: 1.5 },
    scores: ALL_DIMS.map((d, i) => ({
      dimension: d,
      score: i === 1 ? 2.0 : 4.0,
      confidence: 0.85,
      evidence_ids: [`card_${i}#c0`],
      features: { n_sources: 4 },
      reason: `Evidence for ${d}`,
      rubric_version: `${d}@v1`,
      model: "scorer-lora@v1",
    })),
    weakest_dimension: "competition",
    reason: "Weighted score 70.50 >= 70.0 with no floor breaches.",
    what_would_make_go: [
      {
        change: "Raise competition from 2.0 to 3.0",
        dimension: "competition",
        target_score: 3.0,
        new_score: 73.5,
        new_verdict: "GO",
        new_stability: "STABLE",
      },
    ],
    sensitivity: {
      runs: 14,
      flipped: 1,
      flips: [
        {
          perturbation: "weight:feasibility:-20%",
          original_verdict: "GO",
          new_verdict: "PIVOT",
          new_score: 69.9,
        },
      ],
    },
    versions: { engine: "m11@v1", rubrics: "r1", profile_weights: "w1" },
    ...overrides,
  };
}

describe("M1 Web UI Component Tests", () => {
  it("renders VerdictCard with BORDERLINE warning, evidence links, Challenge (U8) and What-If (U7)", async () => {
    const user = userEvent.setup();
    const onWhatIf = vi.fn().mockResolvedValue(undefined);
    const onChallenge = vi.fn().mockResolvedValue(undefined);

    render(
      <VerdictCard
        verdict={makeVerdict()}
        evidenceItems={[
          {
            evidence_id: "card_0#c0",
            card_id: "card_0",
            quote: "Migrations break staging",
            source: "hackernews",
            url: "https://news.ycombinator.com/item?id=1",
          },
        ]}
        onWhatIf={onWhatIf}
        onChallenge={onChallenge}
      />,
    );

    expect(screen.getByText("GO")).toBeInTheDocument();
    expect(screen.getByText(/BORDERLINE/i)).toBeInTheDocument();
    expect(screen.getByText(/weight:feasibility:-20%/i)).toBeInTheDocument();
    expect(screen.getByText(/\[card_0#c0\]/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Apply \(Version 2\)/i }));
    expect(onWhatIf).toHaveBeenCalledTimes(1);

    const challengeButtons = screen.getAllByRole("button", { name: "Challenge" });
    await user.click(challengeButtons[0]);
    await user.click(screen.getByRole("button", { name: "Verify Claim" }));
    expect(onChallenge).toHaveBeenCalledTimes(1);
  });

  it("renders INSUFFICIENT_EVIDENCE explanation banner without guessing (U10)", () => {
    render(
      <VerdictCard
        verdict={makeVerdict({
          verdict: "INSUFFICIENT_EVIDENCE",
          stability: "STABLE",
          reason: "Need at least 3 sources on 2 platforms; got 1 sources on 1 platforms.",
          what_would_make_go: [],
          sensitivity: { runs: 0, flipped: 0, flips: [] },
        })}
      />,
    );

    expect(screen.getByTestId("insufficient-evidence-banner")).toHaveTextContent(
      /abstained instead of guessing/i,
    );
  });

  it("renders U5 clarifying question and U4 budget approval prompt in ValidateView", () => {
    const clarifyRun: RunState = {
      run_id: "run_clarify",
      workflow: "validate",
      status: "waiting_for_answer",
      current_step: "clarify",
      idea_id: "idea_1",
      idea_title: "Short Idea",
      clarifying_question: "Who is the exact target user?",
      approval_prompt: null,
      evidence_items: [],
      verdict: null,
      discover_results: [],
      total_cost_usd: 0,
      tokens_total: 0,
      error: null,
    };

    const { unmount } = render(<ValidateView token="tok" initialRun={clarifyRun} />);
    expect(screen.getByTestId("clarifying-question-box")).toHaveTextContent(
      "Who is the exact target user?",
    );
    unmount();

    const approvalRun: RunState = {
      ...clarifyRun,
      status: "waiting_for_approval",
      clarifying_question: null,
      approval_prompt: {
        action: "deep_search",
        estimated_cost_usd: 0.06,
        reason: "Projected cost $0.0600 exceeds approval threshold $0.0500.",
      },
    };
    render(<ValidateView token="tok" initialRun={approvalRun} />);
    expect(screen.getByTestId("budget-approval-box")).toHaveTextContent("$0.0600");
    expect(screen.getByRole("button", { name: /Approve Deep Search/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Decline/i })).toBeInTheDocument();
  });

  it("renders ProfileView with X-Cache header badge and saves updates (U1)", async () => {
    const user = userEvent.setup();
    const profile: StudentProfile = {
      user_id: "u_1",
      skills: ["python", "docker"],
      hours_per_week: 15,
      weeks_available: 12,
      team_size: 2,
      compute: "laptop",
      goal: "portfolio",
      interests: ["devtools"],
      profile_version: 2,
    };
    const onSave = vi.fn().mockResolvedValue(undefined);
    const onRefresh = vi.fn().mockResolvedValue(undefined);

    render(
      <ProfileView
        profile={profile}
        cacheHeader="HIT"
        onSave={onSave}
        onRefresh={onRefresh}
      />,
    );

    expect(screen.getByText("X-Cache: HIT")).toBeInTheDocument();
    expect(screen.getByText("360 hours")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save Profile" }));
    expect(onSave).toHaveBeenCalledTimes(1);
  });

  it("loads HistoryCompareView and compares two ideas across six dimensions (U9)", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/ideas")) {
        return new Response(
          JSON.stringify([
            {
              id: "idea_a",
              user_id: "u_1",
              title: "Idea Alpha",
              source: "own",
              latest_version: 1,
              latest_verdict: "GO",
              latest_score: 78.0,
              created_at: "2026-12-04T00:00:00Z",
            },
            {
              id: "idea_b",
              user_id: "u_1",
              title: "Idea Beta",
              source: "own",
              latest_version: 1,
              latest_verdict: "PIVOT",
              latest_score: 61.0,
              created_at: "2026-12-04T00:00:00Z",
            },
          ]),
          { status: 200 },
        );
      }
      return new Response(
        JSON.stringify({
          idea_a_id: "idea_a",
          idea_a_title: "Idea Alpha",
          idea_a_verdict: "GO",
          idea_a_score: 78.0,
          idea_b_id: "idea_b",
          idea_b_title: "Idea Beta",
          idea_b_verdict: "PIVOT",
          idea_b_score: 61.0,
          dimensions: ALL_DIMS.map((d) => ({
            dimension: d,
            idea_a_score: 4.0,
            idea_b_score: 3.0,
            delta: 1.0,
          })),
        }),
        { status: 200 },
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<HistoryCompareView token="tok" />);
    await waitFor(() => expect(screen.getAllByText("Idea Alpha").length).toBeGreaterThan(0));
    await user.click(screen.getByRole("button", { name: "Compare Ideas" }));
    await waitFor(() => expect(screen.getByTestId("compare-table")).toBeInTheDocument());
    expect(screen.getByText("demand_pain")).toBeInTheDocument();
    expect(screen.getByTestId("radar-chart")).toBeInTheDocument();

    vi.unstubAllGlobals();
  });

  it("switches across all 4 themes and toggles 3D background preference", async () => {
    const user = userEvent.setup();
    render(
      <ThemeProvider>
        <ThemeSwitcher />
      </ThemeProvider>,
    );

    await user.click(screen.getByTestId("theme-btn-emerald"));
    expect(document.documentElement.dataset.theme).toBe("emerald");

    await user.click(screen.getByTestId("theme-btn-amber"));
    expect(document.documentElement.dataset.theme).toBe("amber");

    await user.click(screen.getByTestId("theme-btn-daylight"));
    expect(document.documentElement.dataset.theme).toBe("daylight");

    const toggleBtn = screen.getByTestId("toggle-3d-btn");
    expect(toggleBtn).toHaveAttribute("aria-pressed", "true");
    await user.click(toggleBtn);
    expect(toggleBtn).toHaveAttribute("aria-pressed", "false");
  });

  it("renders ScoreRing and 6-dimension RadarChart inside VerdictCard", () => {
    render(<VerdictCard verdict={makeVerdict()} />);
    expect(screen.getByTestId("score-ring")).toBeInTheDocument();
    expect(screen.getByTestId("radar-chart")).toBeInTheDocument();
  });

  it("renders Navbar links, user badge, and triggers tab change and sign out", async () => {
    const user = userEvent.setup();
    const onSelectTab = vi.fn();
    const onSignOut = vi.fn();
    render(
      <ThemeProvider>
        <Navbar
          isAuthenticated={true}
          userEmail="student@nu.edu.pk"
          activeTab="discover"
          onSelectTab={onSelectTab}
          onSignOut={onSignOut}
        />
      </ThemeProvider>
    );

    expect(screen.getByText(/IdeaGate/)).toBeInTheDocument();
    for (const label of ["Discover", "Validate", "Profile", "History", "AgenticOps"]) {
      expect(screen.getByRole("button", { name: label })).toBeInTheDocument();
    }
    expect(screen.getByText("student@nu.edu.pk")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "AgenticOps" }));
    expect(onSelectTab).toHaveBeenCalledWith("agentops");

    await user.click(screen.getByRole("button", { name: "Sign Out" }));
    expect(onSignOut).toHaveBeenCalledTimes(1);
  });
});
