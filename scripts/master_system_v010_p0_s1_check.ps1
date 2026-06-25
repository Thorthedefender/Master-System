$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
$FailCount = 0

function Pass($Message) {
    Write-Host "PASS $Message"
}

function Fail($Message) {
    Write-Host "FAIL $Message"
    $script:FailCount += 1
}

function CheckFile($RelativePath) {
    $Path = Join-Path $RepoRoot $RelativePath
    if (Test-Path $Path) {
        Pass "$RelativePath exists"
    } else {
        Fail "$RelativePath missing"
    }
}

function CheckText($RelativePath, $Needle) {
    $Path = Join-Path $RepoRoot $RelativePath
    if (-not (Test-Path $Path)) {
        Fail "$RelativePath missing while checking text [$Needle]"
        return
    }

    $Content = Get-Content -Raw -Path $Path
    if ($Content.Contains($Needle)) {
        Pass "$RelativePath contains [$Needle]"
    } else {
        Fail "missing text [$Needle] in $RelativePath"
    }
}

function CheckNotText($RelativePath, $Needle) {
    $Path = Join-Path $RepoRoot $RelativePath
    if (-not (Test-Path $Path)) {
        Fail "$RelativePath missing while checking forbidden text [$Needle]"
        return
    }

    $Content = Get-Content -Raw -Path $Path
    if ($Content.Contains($Needle)) {
        Fail "forbidden text [$Needle] found in $RelativePath"
    } else {
        Pass "$RelativePath does not contain forbidden text [$Needle]"
    }
}

Write-Host "Master System v010-p0-s1 check"
Write-Host "Repo root: $RepoRoot"

CheckFile "README.md"
CheckFile "full-roadmap.md"
CheckFile "full-roadmap.json"
CheckFile "docs\architecture\market-manager-platform.md"
CheckFile "docs\acceptance-tests\v010-p0-s1.md"
CheckFile "docs\progress\v010-p0-s1-evidence.md"

CheckText "README.md" "Market Manager Platform"
CheckText "README.md" "Roadside Market Manager is the first app controlled by it"
CheckText "docs\architecture\market-manager-platform.md" "Master System is platform-level, not Roadside-only"
CheckText "docs\architecture\market-manager-platform.md" "Future apps must not inherit Roadside Market Manager"
CheckText "docs\architecture\market-manager-platform.md" "The Master System is Thor’s private owner/developer command system for the entire Market Manager Platform"
CheckText "full-roadmap.md" "Market Manager Platform"
CheckText "full-roadmap.json" '"platform": "Market Manager Platform"'

CheckNotText "docs\architecture\market-manager-platform.md" "Master System is Roadside-only"
CheckNotText "README.md" "Master System is Roadside-only"

if ($FailCount -gt 0) {
    Write-Host ""
    Write-Host "RESULT: FAIL ($FailCount issue(s))"
    exit 1
}

Write-Host ""
Write-Host "RESULT: PASS"
exit 0
