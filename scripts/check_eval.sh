#!/usr/bin/env bash
set -euo pipefail

NS="${K8S_NAMESPACE:-idea-validator}"
TAG="${1:-v1}"
REGISTRY="${REGISTRY:-localhost:5001}"

kubectl -n "${NS}" delete job evaluation-harness --ignore-not-found=true

sed "s|localhost:5001/evaluation:v1|${REGISTRY}/evaluation:${TAG}|g" k8s/61-eval-job.yaml | kubectl apply -f -

if ! kubectl -n "${NS}" wait --for=condition=complete job/evaluation-harness --timeout=180s; then
  echo "Evaluation Job failed! Logs:"
  kubectl -n "${NS}" logs job/evaluation-harness --tail=200 || true
  exit 1
fi

kubectl -n "${NS}" logs job/evaluation-harness --tail=200
