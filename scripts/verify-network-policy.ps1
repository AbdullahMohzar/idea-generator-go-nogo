#!/usr/bin/env pwsh
<#
.SYNOPSIS
  Verifies Section 9.3 Calico NetworkPolicy enforcement:
  1. A non-M5 pod (verdict) CANNOT reach external internet.
  2. The M5 pod (tool-layer) CAN reach external internet.
#>
param([string]$Namespace = "idea-validator")
$ErrorActionPreference = "Continue"

Write-Host "1. Testing external internet egress from non-M5 pod (deployment/verdict) -> MUST FAIL..."
$nonM5Blocked = $false
try {
    kubectl -n $Namespace exec deployment/verdict -- python -c "import urllib.request; urllib.request.urlopen('https://hacker-news.firebaseio.com/v0/topstories.json', timeout=5).read()"
    if ($LASTEXITCODE -ne 0) { $nonM5Blocked = $true }
} catch {
    $nonM5Blocked = $true
}
if (-not $nonM5Blocked) {
    throw "SECURITY FAILURE: non-M5 pod reached external internet!"
}
Write-Host "PASS: non-M5 pod external egress blocked by NetworkPolicy."

Write-Host "2. Testing external internet egress from M5 pod (deployment/tool-layer) -> MUST SUCCEED..."
kubectl -n $Namespace exec deployment/tool-layer -- python -c "import urllib.request; d=urllib.request.urlopen('https://hacker-news.firebaseio.com/v0/topstories.json', timeout=10).read(); print('OK bytes=' + str(len(d)))"
if ($LASTEXITCODE -ne 0) {
    throw "M5 tool-layer could not reach external internet!"
}
Write-Host "PASS: M5 tool-layer reached external internet."
