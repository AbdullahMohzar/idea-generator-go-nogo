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
| `scorer` | `2m` | `48Mi` | `75m` / `128Mi` | `500m` / `384Mi` |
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
