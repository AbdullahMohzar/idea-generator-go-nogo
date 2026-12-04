#!/usr/bin/env pwsh
<#
.SYNOPSIS
  Builds and pushes all 14 images tagged by commit SHA to localhost:5001, applies k8s/ manifests,
  runs DB migrations, updates deployment images, and checks rollout status.
#>
param(
    [string]$Tag = "",
    [string]$Registry = "localhost:5001",
    [string]$Namespace = "idea-validator"
)
$ErrorActionPreference = "Stop"

if (-not $Tag) {
    $Tag = (git rev-parse --short HEAD).Trim()
}
Write-Host "Deploying tag '$Tag' from registry '$Registry' into namespace '$Namespace'..."

$services = @{
    "verdict"      = "services/verdict/Dockerfile"
    "gateway"      = "services/gateway/Dockerfile"
    "ui"           = "services/ui/Dockerfile"
    "tool-layer"   = "services/tool-layer/Dockerfile"
    "scouts"       = "services/scouts/Dockerfile"
    "kb"           = "services/kb/Dockerfile"
    "analyst"      = "services/analyst/Dockerfile"
    "critic"       = "services/critic/Dockerfile"
    "ideation"     = "services/ideation/Dockerfile"
    "scorer"       = "services/scorer/Dockerfile"
    "validators"   = "services/validators/Dockerfile"
    "agentops"     = "services/agentops/Dockerfile"
    "orchestrator" = "services/orchestrator/Dockerfile"
    "evaluation"   = "jobs/evaluation/Dockerfile"
}

foreach ($svc in $services.Keys) {
    $df = $services[$svc]
    $img = "${Registry}/${svc}:${Tag}"
    Write-Host "Building & pushing $img..."
    docker build -t $img -f $df .
    if ($LASTEXITCODE -ne 0) { throw "docker build failed for $svc" }
    docker push $img
    if ($LASTEXITCODE -ne 0) { throw "docker push failed for $svc" }
}

kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/01-configmaps.yaml
kubectl apply -f k8s/13-storage-pvcs.yaml

if (-not (kubectl -n $Namespace get secret app-secrets --ignore-not-found)) {
    Write-Host "Creating app-secrets from environment/.env defaults (dev only)..."
    $pgUser = if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "idea_user" }
    $pgPass = if ($env:POSTGRES_PASSWORD) { $env:POSTGRES_PASSWORD } else { "change_me_local_dev" }
    $pgDb   = if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { "idea_validator" }
    $dbUrl  = "postgresql+asyncpg://${pgUser}:${pgPass}@postgres:5432/${pgDb}"
    $jwt    = if ($env:JWT_SECRET) { $env:JWT_SECRET } else { "change_me_jwt_secret_at_least_32_chars" }
    $gem    = if ($env:GEMINI_API_KEY) { $env:GEMINI_API_KEY } else { "" }
    $groq   = if ($env:GROQ_API_KEY) { $env:GROQ_API_KEY } else { "" }
    $gh     = if ($env:GITHUB_TOKEN) { $env:GITHUB_TOKEN } else { "" }

    kubectl -n $Namespace create secret generic app-secrets `
        --from-literal=POSTGRES_USER="$pgUser" `
        --from-literal=POSTGRES_PASSWORD="$pgPass" `
        --from-literal=POSTGRES_DB="$pgDb" `
        --from-literal=DATABASE_URL="$dbUrl" `
        --from-literal=JWT_SECRET="$jwt" `
        --from-literal=GEMINI_API_KEY="$gem" `
        --from-literal=GROQ_API_KEY="$groq" `
        --from-literal=GITHUB_TOKEN="$gh"
}

kubectl apply -f k8s/10-postgres.yaml
kubectl apply -f k8s/11-redis.yaml
kubectl apply -f k8s/12-qdrant.yaml
kubectl -n $Namespace rollout status statefulset/postgres --timeout=180s
kubectl -n $Namespace rollout status statefulset/redis --timeout=180s

kubectl -n $Namespace delete job db-migrate --ignore-not-found=true
(Get-Content k8s/15-migrate-job.yaml -Raw).Replace("localhost:5001/gateway:v1", "${Registry}/gateway:${Tag}") | kubectl apply -f -
kubectl -n $Namespace wait --for=condition=complete job/db-migrate --timeout=180s

kubectl apply -f k8s/20-core-services.yaml
kubectl apply -f k8s/21-data-agent-services.yaml
kubectl apply -f k8s/40-ingress.yaml
kubectl apply -f k8s/45-hpa-gateway.yaml
kubectl apply -f k8s/50-network-policies.yaml
kubectl apply -f k8s/60-cronjobs.yaml

foreach ($svc in @("verdict","gateway","ui","tool-layer","scouts","kb","analyst","critic","ideation","scorer","validators","agentops","orchestrator")) {
    kubectl -n $Namespace set image "deployment/${svc}" "${svc}=${Registry}/${svc}:${Tag}"
}
foreach ($svc in @("verdict","gateway","ui","tool-layer","scouts","kb","analyst","critic","ideation","scorer","validators","agentops","orchestrator")) {
    kubectl -n $Namespace rollout status "deployment/${svc}" --timeout=180s
}
kubectl -n $Namespace get pods
