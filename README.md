# Idea Generator with Go / No-Go

End-to-end interactive multi-agent system for **CS4032 Software Construction and Development** that discovers startup, portfolio, and course-project ideas from public sources (Hacker News, GitHub, YC Public Directory) and produces deterministic, evidence-backed **GO / PIVOT / NO-GO / INSUFFICIENT EVIDENCE** verdicts.

## Architecture & Modules (`M1`–`M14`)

| Module | Directory | Responsibility |
|---|---|---|
| M1 Web UI & API Gateway | `services/ui`, `services/gateway` | React SPA (runtime `/config.js`), auth, profiles, SSE live progress, approvals, verdict cards |
| M2 Profile, Session & Cache | `services/gateway` + Postgres/Redis | Layered backend (`routes` → `services` → `repositories`), 14-table Alembic schema, versioned Redis cache |
| M3 Orchestrator | `services/orchestrator` | Discover & Validate state machines, retries/timeouts, budget approvals, incremental re-runs, SSE |
| M4 Scout Agents | `services/scouts` | Scheduled (`CronJob`) & on-demand collection from HN, GitHub, and YC Directory |
| M5 Tool Layer | `services/tool-layer` | Single internet-egress gateway (allow-list, `robots.txt`, rate limits, cache, prompt-injection sanitizer) |
| M6 / M6i Knowledge Base | `services/kb`, `jobs/ingestion` | Hybrid search (dense + BM25 + cross-encoder rerank), 1,782-card deduplicated snapshot (`data/snapshot_cards.jsonl.gz`) |
| M7 Niche & Trend Analyst | `services/analyst` | Niche clustering, monthly time series, trend slopes, evidence-linked product gaps |
| M8 Idea Generator Agents | `services/ideation` | Bounded Ideator / Gap Analyst / Skeptic debate loop |
| M9 Validation Agents | `services/validators` | 4 parallel rubric scorers combining computed KB features + M10 model |
| M10 / M10t Scoring Model | `services/scorer`, `jobs/finetune` | Kaggle QLoRA fine-tuned 1.5B scorer + schema retry + Gemini/Groq fallback (`train=288`, `test=72`, `eval_60=60`) |
| M11 Verdict Engine | `services/verdict` | Deterministic rule engine (4 hard gates, weighted score, sensitivity check, what-if simulator) |
| M12 Critic & Guardrails | `services/critic` | Claim verification against M6 evidence IDs, input rail, injection wrapper, run-budget guardrails |
| M13 AgenticOps | `services/agentops` | Per-step JSONL traces, deterministic replay, prompt/rubric registry, drift reports, evaluation harness |
| M14 Platform & CI/CD | `.github/workflows`, `Jenkinsfile`, `k8s/` | GitHub Actions (`lint-and-test`, `docker-build-scan`), Jenkins delivery pipeline, Kubernetes (`kind` + Calico `NetworkPolicy`) |

## Quick Start

### 1. Environment & Python Virtualenv (Windows `D:` drive example)
```powershell
copy .env.example .env
# Populate GEMINI_API_KEY, GROQ_API_KEY, GITHUB_TOKEN, and local POSTGRES_PASSWORD / JWT_SECRET

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

### 2. Run Full Test & Quality Gates Locally
```powershell
ruff check .
mypy shared services/verdict services/gateway/src services/tool-layer/src services/scouts/src services/kb/src services/analyst/src services/critic/src services/ideation/src services/scorer/src services/validators/src services/agentops/src services/orchestrator/src jobs/evaluation
pytest services/verdict services/gateway services/tool-layer services/scouts services/kb services/analyst services/critic services/ideation services/scorer services/validators services/agentops services/orchestrator eval/behaviour eval/retrieval eval/k8s jobs/evaluation -v

# UI typecheck + Vitest component tests
cd services/ui
npm ci --ignore-scripts
npm run typecheck
npm run test -- --run
```

### 3. Run Verdict Tuning Comparison & Evaluation Harness
```powershell
python -m jobs.evaluation.run_eval
python -m jobs.evaluation.tune_verdict
```

### 4. Local Development Stack (Docker Compose)
```powershell
docker compose up --build -d
# Web UI: http://localhost:3000  |  API Gateway: http://localhost:8000/docs
```

### 5. Local Kubernetes (`kind` + Calico `NetworkPolicy` + `localhost:5001`)
```powershell
# 1. Create kind cluster with Calico CNI, ingress-nginx, metrics-server, and local registry
.\scripts\setup-kind-cluster.ps1

# 2. Build & push all 14 images, apply k8s/ manifests, run migrations, and roll out deployments
.\scripts\deploy-k8s.ps1

# 3. Verify NetworkPolicy isolation (verdict blocked from internet; M5 tool-layer succeeds)
.\scripts\verify-network-policy.ps1

# 4. Run evaluation harness inside Kubernetes & inspect live app at http://localhost/
kubectl -n idea-validator apply -f k8s/61-eval-job.yaml
kubectl -n idea-validator logs job/evaluation-harness
```

### 6. Jenkins CI/CD Container
```powershell
docker compose -f docker-compose.jenkins.yml up --build -d
# Jenkins UI: http://localhost:8081 (mounts Docker socket and uses 'idea-validator-kubeconfig' credential)
```

## Documentation & Artifacts
- [Design Decision Records](docs/decisions/)
- [Kubernetes Measurements & Verification](docs/k8s_measurements.md)
- [AI-Usage Log](docs/ai_usage_log.md)
- [Team Contribution Table](docs/contribution_table.md)

## Submission & Verification Notes
- **Live Cluster Entry Point:** `http://localhost/` (UI via NGINX) and `http://localhost/api` (Gateway) on `kind` + Calico `v3.29.1`.
- **Jenkins Controller:** `http://localhost:8081` (Sarim's branch update: connected to external `kind` Docker network using internal kubeconfig `D:\dev-cache\kind-internal.kubeconfig`).
- **Final Report & Checklist:** [CS4032_Project_Report.pdf](docs/CS4032_Project_Report.pdf) and [screenshot_checklist.md](docs/screenshot_checklist.md).
