param(
    [switch]$DeployIfBehind,
    [switch]$ValidateOnly,
    [string]$ApprovedRef = 'origin/deploy-approved',
    [string]$StateDir = ''
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Require-Command([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Required command not found: $Name"
    }
}

function Resolve-DeployRoot {
    if ($env:MSC_DEPLOY_ROOT) {
        return [System.IO.Path]::GetFullPath($env:MSC_DEPLOY_ROOT)
    }
    if (-not $env:USERPROFILE) {
        throw 'MSC_DEPLOY_ROOT is required when USERPROFILE is unavailable.'
    }
    return Join-Path $env:USERPROFILE 'MSC'
}

function Resolve-StateRoot {
    if ($StateDir) {
        $root = [System.IO.Path]::GetFullPath($StateDir)
    } elseif ($env:MSC_UPDATE_STATE_DIR) {
        $root = [System.IO.Path]::GetFullPath($env:MSC_UPDATE_STATE_DIR)
    } elseif ($env:LOCALAPPDATA) {
        $root = Join-Path $env:LOCALAPPDATA 'MSC'
    } else {
        $root = Join-Path ([System.IO.Path]::GetTempPath()) 'MSC'
    }
    New-Item -ItemType Directory -Path $root -Force | Out-Null
    return $root
}

$resolvedStateRoot = Resolve-StateRoot
$env:MSC_UPDATE_STATE_DIR = $resolvedStateRoot

function Get-StatePath {
    return Join-Path $resolvedStateRoot 'update-status.json'
}

function Write-UpdateState([hashtable]$State) {
    $payload = [ordered]@{
        checked_at_utc = (Get-Date).ToUniversalTime().ToString('o')
        channel = 'deploy-approved'
        status = $State.status
        local_sha = $State.local_sha
        approved_sha = $State.approved_sha
        deploy_requested = [bool]$State.deploy_requested
        detail = $State.detail
    }
    $payload | ConvertTo-Json | Set-Content -Path (Get-StatePath) -Encoding UTF8
    return $payload
}

if ($ValidateOnly) {
    Require-Command 'git'
    Write-Host 'Pull-checker syntax/preflight loaded successfully.'
    Write-Host "State directory: $resolvedStateRoot"
    Write-Host 'No fetch or deployment is performed in ValidateOnly mode.'
    exit 0
}

Require-Command 'git'
$root = Resolve-DeployRoot
if (-not (Test-Path (Join-Path $root '.git'))) {
    throw "Deployment root is not a Git checkout: $root"
}

Push-Location $root
try {
    git fetch --prune origin main deploy-approved
    if ($LASTEXITCODE -ne 0) {
        throw 'git fetch origin main deploy-approved failed.'
    }

    $localSha = (git rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0) { throw 'Unable to resolve local HEAD.' }

    $approvedSha = (git rev-parse $ApprovedRef).Trim()
    if ($LASTEXITCODE -ne 0) { throw "Unable to resolve approved update ref: $ApprovedRef" }

    if ($localSha -eq $approvedSha) {
        Write-UpdateState @{
            status = 'CURRENT'; local_sha = $localSha; approved_sha = $approvedSha
            deploy_requested = $false; detail = 'Local deployment already matches the latest CI-approved commit.'
        } | ConvertTo-Json -Compress | Write-Output
        exit 0
    }

    git merge-base --is-ancestor $localSha $approvedSha
    $isBehind = ($LASTEXITCODE -eq 0)
    if (-not $isBehind) {
        Write-UpdateState @{
            status = 'DIVERGED'; local_sha = $localSha; approved_sha = $approvedSha
            deploy_requested = $false; detail = 'Local deployment is not an ancestor of deploy-approved. Automatic pull deployment refused.'
        } | ConvertTo-Json -Compress | Write-Output
        exit 2
    }

    if (-not $DeployIfBehind) {
        Write-UpdateState @{
            status = 'UPDATE_AVAILABLE'; local_sha = $localSha; approved_sha = $approvedSha
            deploy_requested = $false; detail = 'A newer CI-approved MSC commit is available.'
        } | ConvertTo-Json -Compress | Write-Output
        exit 0
    }

    $dirty = @(git status --porcelain)
    if ($LASTEXITCODE -ne 0) { throw 'git status failed.' }
    if ($dirty.Count -gt 0) {
        Write-UpdateState @{
            status = 'BLOCKED_DIRTY'; local_sha = $localSha; approved_sha = $approvedSha
            deploy_requested = $false; detail = 'Automatic pull deployment refused because the deployment checkout has uncommitted changes.'
        } | ConvertTo-Json -Compress | Write-Output
        exit 3
    }

    $deployScript = Join-Path $PSScriptRoot 'deploy-main.ps1'
    if (-not (Test-Path $deployScript -PathType Leaf)) {
        throw "Deployment script missing: $deployScript"
    }

    Write-UpdateState @{
        status = 'DEPLOYING'; local_sha = $localSha; approved_sha = $approvedSha
        deploy_requested = $true; detail = 'Pull safety-net found a newer CI-approved commit and started the shared deployment engine.'
    } | Out-Null

    & $deployScript -TargetSha $approvedSha
    if ($LASTEXITCODE -ne 0) {
        throw "Deployment engine exited with code $LASTEXITCODE"
    }

    $newSha = (git rev-parse HEAD).Trim()
    Write-UpdateState @{
        status = 'CURRENT'; local_sha = $newSha; approved_sha = $approvedSha
        deploy_requested = $true; detail = 'Pull safety-net deployment completed successfully.'
    } | ConvertTo-Json -Compress | Write-Output
}
catch {
    $detail = $_.Exception.Message
    try {
        $local = (git rev-parse HEAD 2>$null).Trim()
    } catch { $local = $null }
    try {
        $approved = (git rev-parse $ApprovedRef 2>$null).Trim()
    } catch { $approved = $null }
    Write-UpdateState @{
        status = 'ERROR'; local_sha = $local; approved_sha = $approved
        deploy_requested = [bool]$DeployIfBehind; detail = $detail
    } | ConvertTo-Json -Compress | Write-Output
    throw
}
finally {
    Pop-Location
}
