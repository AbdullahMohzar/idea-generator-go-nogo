#!/usr/bin/env bash
set -euo pipefail

MODE="all"
if [[ "${1:-}" == "--build-only" || "${1:-}" == "--push-only" ]]; then
  MODE="${1}"
  shift
fi

TAG="${1:?Usage: push_images.sh [--build-only|--push-only] <tag>}"
REGISTRY="${REGISTRY:-localhost:5001}"

declare -A SERVICES=(
  ["verdict"]="services/verdict/Dockerfile"
  ["gateway"]="services/gateway/Dockerfile"
  ["ui"]="services/ui/Dockerfile"
  ["tool-layer"]="services/tool-layer/Dockerfile"
  ["scouts"]="services/scouts/Dockerfile"
  ["kb"]="services/kb/Dockerfile"
  ["analyst"]="services/analyst/Dockerfile"
  ["critic"]="services/critic/Dockerfile"
  ["ideation"]="services/ideation/Dockerfile"
  ["scorer"]="services/scorer/Dockerfile"
  ["validators"]="services/validators/Dockerfile"
  ["agentops"]="services/agentops/Dockerfile"
  ["orchestrator"]="services/orchestrator/Dockerfile"
  ["evaluation"]="jobs/evaluation/Dockerfile"
)

for name in "${!SERVICES[@]}"; do
  dockerfile="${SERVICES[$name]}"
  image="${REGISTRY}/${name}:${TAG}"
  if [[ "$MODE" == "all" || "$MODE" == "--build-only" ]]; then
    echo "Building ${image} from ${dockerfile}..."
    docker build -t "${image}" -f "${dockerfile}" .
  fi
  if [[ "$MODE" == "all" || "$MODE" == "--push-only" ]]; then
    echo "Pushing ${image}..."
    docker push "${image}"
  fi
done
