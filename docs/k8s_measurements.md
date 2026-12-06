# Kubernetes Cluster Verification & Resource Measurements (`kind` + Calico)

Captured against local cluster `idea-validator` (`kindest/node:v1.31.2`, Calico `v3.29.1`, `ingress-nginx` `v1.15.1`, `metrics-server` with `--kubelet-insecure-tls`) on 2026-12-05.

## 1. Node & Pod Resource Measurements (`kubectl top`)

Node utilization with all 17 application/infra pods running:

```text
NAME                           CPU(cores)   CPU(%)   MEMORY(bytes)   MEMORY(%)
idea-validator-control-plane   415m         6%       2803Mi          47%
```

Measured pod usage (`kubectl -n idea-validator top pods --sort-by=memory`) and calibrated Kubernetes `requests` / `limits`:

| Pod / Workload | Measured CPU | Measured Memory | Configured Request (CPU / Mem) | Configured Limit (CPU / Mem) |
|---|---|---|---|---|
| `analyst` | `3m` | `143Mi` | `75m` / `160Mi` | `350m` / `384Mi` |
| `kb` | `3m` | `140Mi` | `100m` / `192Mi` | `500m` / `512Mi` |
| `gateway` (2 replicas) | `2m` each | `84Mi`, `75Mi` | `100m` / `128Mi` | `500m` / `384Mi` |
| `tool-layer` | `2m` | `54Mi` | `50m` / `96Mi` | `300m` / `256Mi` |
| `verdict` (2 replicas) | `2m` each | `50Mi`, `46Mi` | `50m` / `96Mi` | `250m` / `256Mi` |
| `critic` | `2m` | `49Mi` | `50m` / `96Mi` | `250m` / `256Mi` |
| `agentops` | `2m` | `49Mi` | `50m` / `96Mi` | `250m` / `256Mi` |
| `scouts` | `2m` | `49Mi` | `50m` / `96Mi` | `250m` / `256Mi` |
| `orchestrator` | `2m` | `49Mi` | `75m` / `128Mi` | `400m` / `320Mi` |
| `scorer` (active GGUF inference) | `2664m` | `1045Mi` | `250m` / `1Gi` | `4000m` / `2Gi` |
| `ideation` | `2m` | `48Mi` | `50m` / `96Mi` | `300m` / `256Mi` |
| `validators` | `2m` | `47Mi` | `50m` / `96Mi` | `300m` / `256Mi` |
| `qdrant-0` | `1m` | `33Mi` | `100m` / `192Mi` | `500m` / `512Mi` |
| `postgres-0` | `4m` | `30Mi` | `100m` / `128Mi` | `500m` / `384Mi` |
| `ui` | `1m` | `7Mi` | `25m` / `48Mi` | `150m` / `128Mi` |
| `redis-0` | `6m` | `6Mi` | `50m` / `64Mi` | `250m` / `192Mi` |

## 2. Calico `NetworkPolicy` Verification (`scripts/verify-network-policy.ps1`)

- Non-M5 pod (`deployment/verdict`) blocked from reaching `https://hacker-news.firebaseio.com/v0/topstories.json`:
  - `urllib.error.URLError: <urlopen error [Errno 101] Network is unreachable>` (`exit code 1`)
  - `PASS: non-M5 pod external egress blocked by NetworkPolicy.`
- M5 pod (`deployment/tool-layer`) allowed to reach external internet:
  - `OK bytes=4501`
  - `PASS: M5 tool-layer reached external internet.`

## 3. Kubernetes Evaluation Harness Job (`job/evaluation-harness`)

```text
job.batch/evaluation-harness condition met
Evaluation complete: 27/30 matched (agreement=90.00%, false_go_on_nogo=0/10, baseline_passed=True)
Behaviour checks: {"all_scores_have_evidence_ids": true, "budget_guard_enforced": true, "prompt_injection_blocked": true}
```

## 4. Ingress Single Entry Point Smoke Test (`http://localhost`)

- `GET http://localhost/` -> `HTTP 200` (React SPA `index.html`)
- `GET http://localhost/config.js` -> `HTTP 200` (`window.__APP_CONFIG__ = { API_BASE_URL: "/api" };`)
- `GET http://localhost/api/health` -> `HTTP 200` (`{"status":"ok","service":"gateway"}`)
- `GET http://localhost/api/ready` -> `HTTP 200` (`{"status":"ready","postgres":"ok","redis":"ok"}`)
- `GET http://localhost/api/metrics` -> `HTTP 200` (Prometheus exposition metrics)

## 5. Rolling Update & Rollback (`deployment/gateway`)

- Pushed broken tag `localhost:5001/gateway:bad-release-demo` (`maxUnavailable: 0`, `maxSurge: 1`):
  - Existing 2 replicas (`gateway-5746f484ff-lt545`, `gateway-5746f484ff-xr9xm`) remained `1/1 Running` while `gateway-9b69bd4fc-7bmlq` stayed `0/1 ImagePullBackOff`.
- Executed `kubectl -n idea-validator rollout undo deployment/gateway`:
  - `deployment.apps/gateway rolled back`
  - `deployment "gateway" successfully rolled out` (`gateway-9b69bd4fc-7bmlq` terminated cleanly).

## 6. Live M10 Fine-Tuned GGUF Serving Verification

- **GitHub Release Asset (`v1.0-scorer-gguf`):**
  - URL: `https://github.com/AbdullahMohzar/idea-generator-go-nogo/releases/download/v1.0-scorer-gguf/scorer-qwen25-1.5b-q4_k_m.gguf` (`HTTP/1.1 302 Found`, `986,048,192` bytes)
  - SHA-256: `125d8ff9ac719e58053cba84096c3da422b8f6c87fc6f78b15bd274fe607673c`
- **PVC Seeding & Import Job (`model-pvc`, `job/model-import`):**
  ```text
  GGUF ready at /models/scorer-qwen25-1.5b-q4_k_m.gguf (986048192 bytes, sha256=125d8ff9ac719e58)
  ```
- **Readiness Endpoint (`GET http://127.0.0.1:8000/ready` inside `deployment/scorer`):**
  ```json
  {"status":"ready","active_model":"scorer-lora-gguf:scorer-qwen25-1.5b-q4_k_m.gguf","rubrics":["competition@v1","demand_pain@v1","differentiation@v1","feasibility@v1","learning@v1","risk@v1"]}
  ```
- **Live End-to-End Inference (`POST http://localhost/api/validate` for `KubePolicySim-GGUF`):**
  - End-to-end latency on 4-core `Intel Core i5-8350U @ 1.70GHz` host (`HTTP 200`): `377.15s` (`171.96s` cold mmap first call + `46.90s`, `39.18s`, `38.43s`, `38.38s`, `38.69s` warm calls; `0` retries, `0` fallbacks).
  - Verdict: `GO` (`Stability: STABLE`, `Score: 78.8`).
  - All 6 dimensions scored directly by `scorer-lora-gguf:scorer-qwen25-1.5b-q4_k_m.gguf` citing real KB chunk IDs (`card_4f7c0cc13cff#c1`, `card_4edc2964932b#c2`, `card_3b78fda0409a#c6`):
    - `demand_pain`: `4.0` (`conf=0.85`)
    - `competition`: `4.5` (`conf=0.80`)
    - `differentiation`: `3.0` (`conf=0.80`)
    - `feasibility`: `4.5` (`conf=0.85`)
    - `learning`: `3.2` (`conf=0.85`)
    - `risk`: `4.5` (`conf=0.85`)
- **Active Resource Usage During/After Inference (`kubectl -n idea-validator top`):**
  - `scorer-7f98f6cfff-mtc6z`: `2664m` CPU, `1045Mi` memory (`0` restarts)
  - Node `idea-validator-control-plane`: `3613m` CPU (`60%`), `3374Mi` memory (`56%`)
