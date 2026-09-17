param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('desktop','android')]
    [string]$Platform,

    [Parameter(Mandatory=$true)]
    [string]$Version,

    [Parameter(Mandatory=$true)]
    [string]$ArtifactPath,

    [Parameter(Mandatory=$true)]
    [string]$Sha256Path,

    [string]$SignatureReportPath = '',
    [string]$CacheRoot = '',
    [switch]$ValidateOnly
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Resolve-DeployRoot {
    if ($env:MSC_DEPLOY_ROOT) {
        return [System.IO.Path]::GetFullPath($env:MSC_DEPLOY_ROOT)
    }
    if (-not $env:USERPROFILE) {
        throw 'MSC_DEPLOY_ROOT is required when USERPROFILE is unavailable.'
    }
    return Join-Path $env:USERPROFILE 'MSC'
}

function Resolve-CacheRoot {
    if ($CacheRoot) {
        return [System.IO.Path]::GetFullPath($CacheRoot)
    }
    if ($env:MSC_UPDATE_CACHE_DIR) {
        return [System.IO.Path]::GetFullPath($env:MSC_UPDATE_CACHE_DIR)
    }
    return Join-Path (Resolve-DeployRoot) 'runtime\update-cache'
}

if (-not $Version.Trim()) { throw 'Version is required.' }
if (-not (Test-Path $ArtifactPath -PathType Leaf)) { throw "Artifact not found: $ArtifactPath" }
if (-not (Test-Path $Sha256Path -PathType Leaf)) { throw "Checksum file not found: $Sha256Path" }

$artifact = Get-Item $ArtifactPath
$expectedLine = (Get-Content $Sha256Path -TotalCount 1).Trim()
$expected = ($expectedLine -split '\s+')[0].ToLowerInvariant()
if ($expected -notmatch '^[0-9a-f]{64}$') { throw "Invalid SHA-256 in checksum file: $Sha256Path" }
$actual = (Get-FileHash $artifact.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -ne $expected) { throw "Artifact checksum mismatch. Expected $expected, got $actual" }

if ($SignatureReportPath -and -not (Test-Path $SignatureReportPath -PathType Leaf)) {
    throw "Signature report not found: $SignatureReportPath"
}

$root = Resolve-CacheRoot
$targetDir = Join-Path $root $Platform
$extension = if ($Platform -eq 'desktop') { '.exe' } else { '.apk' }
$canonicalName = "MSC-Control-Center-$Version$extension"
$canonicalPath = Join-Path $targetDir $canonicalName
$latestPath = Join-Path $targetDir 'latest.json'
$signatureName = if ($SignatureReportPath) { 'signature.txt' } else { $null }

$metadata = [ordered]@{
    schema = 'MSC-CLIENT-UPDATE-1.0'
    platform = $Platform
    version = $Version
    filename = $canonicalName
    sha256 = $actual
    size_bytes = [int64]$artifact.Length
    staged_at_utc = (Get-Date).ToUniversalTime().ToString('o')
    signature_report = $signatureName
    download_path = "/api/update/download/$Platform"
    prompted_install = $true
    source = 'github-actions-artifact'
}

if ($ValidateOnly) {
    Write-Host 'Client artifact staging preflight OK.'
    Write-Host "Platform: $Platform"
    Write-Host "Version: $Version"
    Write-Host "SHA-256: $actual"
    Write-Host "Cache root: $root"
    exit 0
}

New-Item -ItemType Directory -Path $targetDir -Force | Out-Null
$tmpArtifact = "$canonicalPath.tmp"
$tmpMetadata = "$latestPath.tmp"
Copy-Item $artifact.FullName $tmpArtifact -Force
if ((Get-FileHash $tmpArtifact -Algorithm SHA256).Hash.ToLowerInvariant() -ne $actual) {
    Remove-Item $tmpArtifact -Force -ErrorAction SilentlyContinue
    throw 'Checksum changed while staging artifact.'
}
Move-Item $tmpArtifact $canonicalPath -Force

if ($SignatureReportPath) {
    Copy-Item $SignatureReportPath (Join-Path $targetDir $signatureName) -Force
}

$metadata | ConvertTo-Json | Set-Content -Path $tmpMetadata -Encoding UTF8
Move-Item $tmpMetadata $latestPath -Force

Write-Host "Staged $Platform client $Version"
Write-Host "Artifact: $canonicalPath"
Write-Host "Metadata: $latestPath"
Write-Output ($metadata | ConvertTo-Json -Compress)
