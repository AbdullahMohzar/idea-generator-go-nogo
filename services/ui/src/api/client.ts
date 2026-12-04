import type {
  AuthResponse,
  DashboardSummary,
  DimensionName,
  DriftReport,
  IdeaComparisonResponse,
  IdeaSummary,
  IdeaVersionDetail,
  RunEvent,
  RunState,
  StudentProfile,
  StudentProfileUpdate,
  TraceRecord,
  VerdictResult,
  WhatIfOption,
  WhatIfResponse,
} from "../types/api";

declare global {
  interface Window {
    __APP_CONFIG__?: {
      API_BASE_URL?: string;
    };
  }
}

export function getApiBaseUrl(): string {
  const runtimeUrl = window.__APP_CONFIG__?.API_BASE_URL;
  let base = runtimeUrl || "http://localhost:8000";
  while (base.endsWith("/")) {
    base = base.slice(0, -1);
  }
  return base;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export interface ApiResponse<T> {
  data: T;
  cacheHeader: string | null;
}

async function requestJson<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null,
): Promise<ApiResponse<T>> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const resp = await fetch(`${getApiBaseUrl()}${path}`, {
    ...options,
    headers,
  });
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const errBody = (await resp.json()) as { detail?: string };
      if (errBody.detail) detail = errBody.detail;
    } catch {
      const txt = await resp.text();
      if (txt) detail = txt;
    }
    throw new ApiError(resp.status, detail);
  }
  const data = (await resp.json()) as T;
  return { data, cacheHeader: resp.headers.get("X-Cache") };
}

export const apiClient = {
  register(email: string, password: string) {
    return requestJson<AuthResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  },
  login(email: string, password: string) {
    return requestJson<AuthResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  },
  getProfile(token: string) {
    return requestJson<StudentProfile>("/profile", { method: "GET" }, token);
  },
  updateProfile(token: string, patch: StudentProfileUpdate) {
    return requestJson<StudentProfile>(
      "/profile",
      { method: "PUT", body: JSON.stringify(patch) },
      token,
    );
  },
  discover(token: string, nicheWish: string, maxIdeas = 4) {
    return requestJson<RunState>(
      "/discover",
      {
        method: "POST",
        body: JSON.stringify({ niche_wish: nicheWish, max_rounds: 2, max_ideas: maxIdeas }),
      },
      token,
    );
  },
  validate(
    token: string,
    payload: {
      idea_title: string;
      idea_text: string;
      deep_search: boolean;
      estimated_hours?: number;
    },
  ) {
    return requestJson<RunState>(
      "/validate",
      { method: "POST", body: JSON.stringify(payload) },
      token,
    );
  },
  answerClarification(token: string, runId: string, answer: string) {
    return requestJson<RunState>(
      `/runs/${runId}/answer`,
      { method: "POST", body: JSON.stringify({ answer }) },
      token,
    );
  },
  approveBudget(token: string, runId: string, approved: boolean) {
    return requestJson<RunState>(
      `/runs/${runId}/approve`,
      { method: "POST", body: JSON.stringify({ approved }) },
      token,
    );
  },
  challenge(
    token: string,
    ideaId: string,
    payload: { run_id: string; dimension: DimensionName; claim_to_challenge: string },
  ) {
    return requestJson<VerdictResult>(
      `/ideas/${ideaId}/challenge`,
      { method: "POST", body: JSON.stringify(payload) },
      token,
    );
  },
  whatIf(token: string, ideaId: string, runId: string, opt: WhatIfOption) {
    return requestJson<WhatIfResponse>(
      `/ideas/${ideaId}/whatif`,
      {
        method: "POST",
        body: JSON.stringify({
          run_id: runId,
          override_dimension: opt.dimension,
          override_score: opt.target_score,
        }),
      },
      token,
    );
  },
  listIdeas(token: string) {
    return requestJson<IdeaSummary[]>("/ideas", { method: "GET" }, token);
  },
  listVersions(token: string, ideaId: string) {
    return requestJson<IdeaVersionDetail[]>(`/ideas/${ideaId}/versions`, { method: "GET" }, token);
  },
  compareIdeas(token: string, ideaA: string, ideaB: string) {
    return requestJson<IdeaComparisonResponse>(
      `/compare?idea_a=${encodeURIComponent(ideaA)}&idea_b=${encodeURIComponent(ideaB)}`,
      { method: "GET" },
      token,
    );
  },
  getDashboard(token: string) {
    return requestJson<DashboardSummary>("/agentops/dashboard", { method: "GET" }, token);
  },
  getRunTrace(token: string, runId: string) {
    return requestJson<TraceRecord[]>(`/agentops/runs/${runId}/trace`, { method: "GET" }, token);
  },
  getDrift(token: string) {
    return requestJson<DriftReport>("/agentops/drift", { method: "GET" }, token);
  },
  async fetchRunEvents(token: string, runId: string): Promise<RunEvent[]> {
    const resp = await fetch(`${getApiBaseUrl()}/runs/${runId}/events`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!resp.ok) return [];
    const text = await resp.text();
    const events: RunEvent[] = [];
    for (const line of text.split("\n")) {
      if (line.startsWith("data: ")) {
        try {
          events.push(JSON.parse(line.slice(6)) as RunEvent);
        } catch {
          // ignore malformed SSE chunk
        }
      }
    }
    return events;
  },
};
