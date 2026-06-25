$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p4-s3 check"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Write-Host "Repo root: $RepoRoot"

$issues = 0

function Pass($msg) {
  Write-Host "PASS $msg"
}

function Fail($msg) {
  Write-Host "FAIL $msg"
  $script:issues += 1
}

function CheckPath($rel) {
  $path = Join-Path $RepoRoot $rel
  if (Test-Path $path) {
    Pass "$rel exists"
  } else {
    Fail "$rel missing"
  }
}

function CheckText($rel, $needle) {
  $path = Join-Path $RepoRoot $rel
  if (-not (Test-Path $path)) {
    Fail "$rel missing"
    return
  }
  $text = Get-Content $path -Raw
  if ($text.Contains($needle)) {
    Pass "$rel contains [$needle]"
  } else {
    Fail "missing text [$needle] in $rel"
  }
}

function CheckJsonText($rel, $needle) {
  $path = Join-Path $RepoRoot $rel
  if (-not (Test-Path $path)) {
    Fail "$rel missing"
    return
  }
  try {
    $raw = Get-Content $path -Raw
    $null = $raw | ConvertFrom-Json
    if ($raw.Contains($needle)) {
      Pass "$rel valid JSON and contains [$needle]"
    } else {
      Fail "missing JSON text [$needle] in $rel"
    }
  } catch {
    Fail "$rel is not valid JSON"
  }
}

$requiredPaths = @(
  "apps\master-system\web\routes\master\lab\visualizer\index.html",
  "apps\master-system\route-contracts\lab-ai-visualizer-route.json",
  "docs\architecture\lab-ai-visualizer-placeholder.md",
  "docs\acceptance-tests\v010-p4-s3.md",
  "docs\progress\v010-p4-s3-evidence.md",
  "docs\dev-prompts\v010-p4-s3.md",
  "scripts\master_system_v010_p4_s3_check.cmd",
  "scripts\master_system_v010_p4_s3_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\lab\visualizer\index.html" "Master System Lab AI Visualizer"
CheckText "apps\master-system\web\routes\master\lab\visualizer\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\lab\visualizer\index.html" "Local -> Master -> Lab -> Thor Approve -> Master -> Local Model"
CheckText "apps\master-system\web\routes\master\lab\visualizer\index.html" "No visualization rendering is built in this slice"
CheckText "apps\master-system\web\routes\master\lab\visualizer\index.html" "No result ingestion is built in this slice"
CheckText "apps\master-system\web\routes\master\lab\visualizer\index.html" "No model calls are built in this slice"
CheckText "apps\master-system\web\routes\master\lab\visualizer\index.html" "No code execution is built in this slice"
CheckText "apps\master-system\web\routes\master\lab\visualizer\index.html" "platform-level, not Roadside-only"

CheckJsonText "apps\master-system\route-contracts\lab-ai-visualizer-route.json" '"route": "/master/lab/visualizer"'
CheckJsonText "apps\master-system\route-contracts\lab-ai-visualizer-route.json" '"status": "placeholder_shell"'
CheckJsonText "apps\master-system\route-contracts\lab-ai-visualizer-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\lab-ai-visualizer-route.json" '"visualization_rendering_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-visualizer-route.json" '"live_diagrams_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-visualizer-route.json" '"result_ingestion_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-visualizer-route.json" '"test_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-visualizer-route.json" '"code_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-visualizer-route.json" '"model_calls_enabled": false'
CheckJsonText "apps\master-system\route-contracts\lab-ai-visualizer-route.json" '"automation_enabled": false'

CheckText "docs\architecture\lab-ai-visualizer-placeholder.md" "/master/lab/visualizer"
CheckText "docs\architecture\lab-ai-visualizer-placeholder.md" "No visualization rendering is built in this slice"
CheckText "docs\architecture\lab-ai-visualizer-placeholder.md" "No result ingestion is built in this slice"
CheckText "docs\architecture\lab-ai-visualizer-placeholder.md" "No code execution is built in this slice"
CheckText "docs\architecture\lab-ai-placeholder-routes.md" "v010-p4-s3 Lab AI Visualizer Placeholder"

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p4-s2"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p4-s3"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p4-s4"'
CheckJsonText "full-roadmap.json" '"lab_ai_visualizer_route_contract": "apps/master-system/route-contracts/lab-ai-visualizer-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
