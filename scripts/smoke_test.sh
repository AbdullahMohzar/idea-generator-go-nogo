#!/usr/bin/env bash
set -euo pipefail

NS="${K8S_NAMESPACE:-idea-validator}"

echo "Checking rollout status of core deployments in namespace '${NS}'..."
for deploy in verdict gateway ui orchestrator agentops tool-layer scouts kb analyst critic ideation scorer validators; do
  kubectl -n "${NS}" rollout status "deployment/${deploy}" --timeout=180s
done

echo "Probing gateway /health, /ready, and /metrics..."
kubectl -n "${NS}" exec deployment/gateway -- python -c "
import urllib.request
for path in ('/health', '/ready', '/metrics'):
    with urllib.request.urlopen('http://127.0.0.1:8000' + path, timeout=5) as resp:
        assert resp.status == 200, f'{path} returned {resp.status}'
print('Gateway health, ready, and metrics checks passed.')
"
