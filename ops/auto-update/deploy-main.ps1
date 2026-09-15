param(
    [string]$TargetSha = $env:GITHUB_SHA,
    [switch]$ValidateOnly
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

function Resolve-ComposeFile([string]$Root) {
    if ($env:MSC_DEPLOY_COMPOSE_FILE) {
        $candidate = $env:MSC_DEPLOY_COMPOSE_FILE
        if (-not [System.IO.Path]::IsPathRooted($candidate)) {
            $candidate = Join-Path $Root $candidate
        }
        return [System.IO.Path]::GetFullPath($candidate)
    }

    $candidates = @(
        (Join-Path $Root 'docker\compose\msc.integrated.yml'),
        (Join-Path $Root 'docker-compose.yml')
    )
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate -PathType Leaf) { return $candidate }
    }
    throw 'No deployment compose file found. Set MSC_DEPLOY_COMPOSE_FILE explicitly.'
}

function Test-HttpHealth([string]$Url, [int]$TimeoutSeconds = 90) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        try {
            $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 4
            if ([int]$response.StatusCode -ge 200 -and [int]$response.StatusCode -lt 300) {
                return $true
            }
        } catch {
            Start-Sleep -Seconds 3
        }
    } while ((Get-Date) -lt $deadline)
    return $false
}

function Write-DeployState([string]$Sha, [string]$ComposeFile, [string]$HealthUrl) {
    $base = if ($env:LOCALAPPDATA) { Join-Path $env:LOCALAPPDATA 'MSC' } else { Join-Path ([System.IO.Path]::GetTempPath()) 'MSC' }
    New-Item -ItemType Directory -Path $base -Force | Out-Null
    $state = [ordered]@{
        deployed_sha = $Sha
        deployed_at_utc = (Get-Date).ToUniversalTime().ToString('o')
        compose_file = $ComposeFile
        health_url = $HealthUrl
        auto_update_channel = 'main'
    }
    $state | ConvertTo-Json | Set-Content -Path (Join-Path $base 'deploy-state.json') -Encoding UTF8
}

if ($ValidateOnly) {
    Require-Command 'git'
    Write-Host 'Auto-update deploy script syntax/preflight loaded successfully.'
    Write-Host 'Runtime deployment is intentionally skipped in ValidateOnly mode.'
    exit 0
}

Require-Command 'git'
Require-Command 'docker'

$root = Resolve-DeployRoot
if (-not (Test-Path (Join-Path $root '.git'))) {
    throw "Deployment root is not a Git checkout: $root"
}

$project = if ($env:MSC_DEPLOY_PROJECT) { $env:MSC_DEPLOY_PROJECT } else { 'msc' }
$healthUrl = if ($env:MSC_DEPLOY_HEALTH_URL) { $env:MSC_DEPLOY_HEALTH_URL } else { 'http://127.0.0.1:8010/api/health' }

Push-Location $root
try {
    $dirty = @(git status --porcelain)
    if ($LASTEXITCODE -ne 0) { throw 'git status failed.' }
    if ($dirty.Count -gt 0) {
        throw 'Auto-update refused: deployment checkout has uncommitted changes. Commit/stash them or use a dedicated clean deployment checkout.'
    }

    $previousSha = (git rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0) { throw 'Unable to read current deployment SHA.' }

    git fetch --prune origin main
    if ($LASTEXITCODE -ne 0) { throw 'git fetch origin main failed.' }

    $remoteSha = (git rev-parse origin/main).Trim()
    if ($LASTEXITCODE -ne 0) { throw 'Unable to resolve origin/main.' }

    if ($TargetSha -and $TargetSha.Trim() -and $remoteSha -ne $TargetSha.Trim()) {
        throw "Refusing deploy: workflow target $TargetSha does not match origin/main $remoteSha."
    }

    git checkout main
    if ($LASTEXITCODE -ne 0) { throw 'Unable to checkout local main branch.' }
    git merge --ff-only origin/main
    if ($LASTEXITCODE -ne 0) { throw 'Local main could not fast-forward to origin/main.' }

    $deployedSha = (git rev-parse HEAD).Trim()
    $composeFile = Resolve-ComposeFile $root
    if (-not (Test-Path $composeFile -PathType Leaf)) {
        throw "Compose file does not exist: $composeFile"
    }

    Write-Host "Deploying MSC main $deployedSha"
    Write-Host "Compose: $composeFile"
    Write-Host "Project: $project"

    docker compose -p $project -f $composeFile config | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'docker compose config validation failed.' }

    try {
        docker compose -p $project -f $composeFile up -d --build
        if ($LASTEXITCODE -ne 0) { throw 'docker compose up failed.' }

        if (-not (Test-HttpHealth $healthUrl 90)) {
            throw "Deployment did not become healthy at $healthUrl within 90 seconds."
        }

        Write-DeployState $deployedSha $composeFile $healthUrl
        Write-Host "MSC auto-update complete: $deployedSha"
    } catch {
        $deployError = $_
        Write-Warning "Deployment failed. Attempting rollback to $previousSha"
        git reset --hard $previousSha | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw "Deployment failed and rollback checkout failed. Original error: $($deployError.Exception.Message)"
        }

        $rollbackCompose = Resolve-ComposeFile $root
        docker compose -p $project -f $rollbackCompose up -d --build
        if ($LASTEXITCODE -ne 0) {
            throw "Deployment failed and rollback compose failed. Original error: $($deployError.Exception.Message)"
        }

        if (-not (Test-HttpHealth $healthUrl 90)) {
            throw "Deployment failed and rollback did not restore health. Original error: $($deployError.Exception.Message)"
        }

        throw "Deployment failed; previous version restored successfully. Original error: $($deployError.Exception.Message)"
    }
}
finally {
    Pop-Location
}
