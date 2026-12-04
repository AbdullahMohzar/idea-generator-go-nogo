#!/usr/bin/env pwsh
<#
.SYNOPSIS
  Creates an idempotent local kind cluster with a localhost:5001 Docker registry,
  Calico CNI (enforcing Kubernetes NetworkPolicy), ingress-nginx, and metrics-server.
#>
$ErrorActionPreference = "Continue"

$ClusterName = "idea-validator"
$RegistryName = "kind-registry"
$RegistryPort = "5001"
$Namespace = "idea-validator"

foreach ($tool in @("docker", "kind", "kubectl")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "Required CLI '$tool' is not installed or not on PATH."
    }
}

Write-Host "1. Ensuring local Docker registry '$RegistryName' on localhost:$RegistryPort..."
$existingReg = @(& docker ps -a --format '{{.Names}}')
if ($existingReg -notcontains $RegistryName) {
    docker run -d --restart=always -p "127.0.0.1:${RegistryPort}:5000" --network bridge --name $RegistryName registry:2 | Out-Null
} else {
    $regRunning = docker inspect -f '{{.State.Running}}' $RegistryName
    if ($regRunning -ne "true") {
        docker start $RegistryName | Out-Null
    }
}

Write-Host "2. Checking if kind cluster '$ClusterName' exists..."
$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
$clusters = @(kind get clusters 2>$null)
$ErrorActionPreference = $prevEap
if ($clusters -notcontains $ClusterName) {
    $kindConfig = @"
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
networking:
  disableDefaultCNI: true
  podSubnet: "192.168.0.0/16"
containerdConfigPatches:
- |-
  [plugins."io.containerd.grpc.v1.cri".registry]
    config_path = "/etc/containerd/certs.d"
nodes:
- role: control-plane
  kubeadmConfigPatches:
  - |
    kind: InitConfiguration
    nodeRegistration:
      kubeletExtraArgs:
        node-labels: "ingress-ready=true"
  extraPortMappings:
  - containerPort: 80
    hostPort: 80
    protocol: TCP
  - containerPort: 443
    hostPort: 443
    protocol: TCP
"@
    $tmpCfg = [System.IO.Path]::GetTempFileName()
    Set-Content -Path $tmpCfg -Value $kindConfig -Encoding UTF8
    try {
        kind create cluster --name $ClusterName --config $tmpCfg
        if ($LASTEXITCODE -ne 0) { throw "kind create cluster failed with exit code $LASTEXITCODE" }
    } finally {
        Remove-Item $tmpCfg -Force -ErrorAction SilentlyContinue
    }
}

Write-Host "3. Wiring containerd registry mirror for localhost:$RegistryPort..."
$nodes = kind get nodes --name $ClusterName
foreach ($node in $nodes) {
    docker exec $node mkdir -p "/etc/containerd/certs.d/localhost:${RegistryPort}"
    $hostsToml = @"
[host."http://${RegistryName}:5000"]
"@
    $hostsToml | docker exec -i $node cp /dev/stdin "/etc/containerd/certs.d/localhost:${RegistryPort}/hosts.toml"
}

$connected = docker inspect -f '{{json .NetworkSettings.Networks}}' $RegistryName
if ($connected -notmatch '"kind"') {
    docker network connect kind $RegistryName
}

$regConfigMap = @"
apiVersion: v1
kind: ConfigMap
metadata:
  name: local-registry-hosting
  namespace: kube-public
data:
  localRegistryHosting.v1: |
    host: "localhost:${RegistryPort}"
    help: "https://kind.sigs.k8s.io/docs/user/local-registry/"
"@
$regConfigMap | kubectl apply -f -

Write-Host "4. Installing Calico CNI (for NetworkPolicy enforcement)..."
kubectl apply -f https://raw.githubusercontent.com/projectcalico/calico/v3.29.1/manifests/calico.yaml
kubectl -n kube-system rollout status daemonset/calico-node --timeout=180s

Write-Host "5. Installing ingress-nginx for kind..."
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/main/deploy/static/provider/kind/deploy.yaml

Write-Host "6. Installing metrics-server (with --kubelet-insecure-tls for kind)..."
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
$msArgs = kubectl -n kube-system get deployment metrics-server -o jsonpath='{.spec.template.spec.containers[0].args}'
if ($msArgs -notmatch '--kubelet-insecure-tls') {
    $patchFile = [System.IO.Path]::GetTempFileName()
    '[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]' | Set-Content -Path $patchFile -Encoding Ascii
    kubectl -n kube-system patch deployment metrics-server --type=json --patch-file $patchFile
    Remove-Item $patchFile -Force -ErrorAction SilentlyContinue
}

Write-Host "7. Creating namespace '$Namespace'..."
kubectl create namespace $Namespace --dry-run=client -o yaml | kubectl apply -f -

Write-Host "Done! Cluster '$ClusterName' with Calico NetworkPolicy and localhost:$RegistryPort is ready."
