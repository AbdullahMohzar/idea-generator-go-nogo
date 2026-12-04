# Idea Generator with Go / No-Go

End-to-end interactive multi-agent system for **CS4032 Software Construction and Development** that discovers startup/portfolio/course project ideas from public sources (Hacker News, GitHub, YC Public Directory) and produces explainable, evidence-backed **GO / PIVOT / NO-GO / INSUFFICIENT EVIDENCE** verdicts.

## Architecture & Modules

| Module | Directory | Responsibility |
|---|---|---|
| M1 Web UI & API Gateway | `services/ui`, `services/gateway` | Login, profiles, SSE progress stream, approval prompts, verdict cards |
| M2 Profile, Session & Cache | `services/gateway` + Postgres/Redis | Layered backend (`routes` → `services` → `repositories`), Alembic migrations, versioned Redis cache |
| M3 Orchestrator | `services/orchestrator` | Discover & Validate state machines, retries, budgets, incremental re-runs |
| M4 Scout Agents | `services/scouts` | Scheduled (`CronJob`) & on-demand ingestion from HN, GitHub, YC Directory |
| M5 Tool Layer | `services/tool-layer` | Single internet-egress gateway (allow-list, `robots.txt`, rate limits, cache, prompt-injection sanitizer) |
| M6 / M6i Knowledge Base | `services/kb`, `jobs/ingestion` | Hybrid search (Qdrant dense + BM25 + cross-encoder rerank), deduplicated idea cards |
| M7 Niche & Trend Analyst | `services/analyst` | Niche clustering, monthly time series, trend slopes, gap extraction |
| M8 Idea Generator Agents | `services/ideation` | Ideator, Gap Analyst & Skeptic bounded debate loop |
| M9 Validation Agents | `services/validators` | 4 parallel rubric scorers combining computed KB features + M10 model |
| M10 / M10t Scoring Model | `services/scorer`, `jobs/finetune` | Kaggle QLoRA fine-tuned 1.5B GGUF scorer + schema retry + Gemini/Groq fallback |
| M11 Verdict Engine | `services/verdict` | Deterministic rule engine (4 hard gates, weighted score, sensitivity, what-if) |
| M12 Critic & Guardrails | `services/critic` | Claim verification against M6 evidence, input rail, injection defense, budget gates |
| M13 AgenticOps | `services/agentops` | Per-step JSONL traces, replay, behaviour tests, drift reports, evaluation harness, metrics |
| M14 Platform & CI/CD | `.github/workflows`, `Jenkinsfile`, `k8s/` | PR checks (GitHub Actions), delivery pipeline (Jenkins), Kubernetes (`kind` + Calico `NetworkPolicy`) |

## Quick Start (Local Development)

### 1. Environment
```powershell
copy .env.example .env
# Fill in GEMINI_API_KEY, GROQ_API_KEY, GITHUB_TOKEN, and local secrets
```

### 2. Run M11 Verdict Engine Tests (Python 3.12)
```powershell
D:\python.exe -m venv "D:\SCD Project\.venv"
& "D:\SCD Project\.venv\Scripts\Activate.ps1"
$env:PIP_CACHE_DIR = "D:\dev-cache\pip"
pip install -r requirements-dev.txt
ruff check .
mypy shared services/verdict
pytest services/verdict -v
```

### 3. Run Local Infrastructure + Verdict Service (Docker Compose)
```powershell
docker compose up --build -d
# Verdict engine: http://localhost:8001/health and http://localhost:8001/ready
```

### 4. Local Kubernetes (`kind` + Calico `NetworkPolicy` + `localhost:5001` Registry)
```powershell
./scripts/setup-kind-cluster.ps1
```

## Documentation
- [Design Decision Records](docs/decisions/)
- [AI-Usage Log](docs/ai_usage_log.md)
- [Team Contribution Table](docs/contribution_table.md)
