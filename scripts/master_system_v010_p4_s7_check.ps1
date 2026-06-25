$ErrorActionPreference = "Stop"

Write-Host "Master System v010-p4-s7 check"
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
  "apps\master-system\web\routes\master\local-model\index.html",
  "apps\master-system\route-contracts\local-model-boundary-route.json",
  "docs\architecture\local-model-boundary-placeholder.md",
  "docs\policies\local-model-boundary-rules.md",
  "docs\acceptance-tests\v010-p4-s7.md",
  "docs\progress\v010-p4-s7-evidence.md",
  "docs\dev-prompts\v010-p4-s7.md",
  "scripts\master_system_v010_p4_s7_check.cmd",
  "scripts\master_system_v010_p4_s7_check.ps1"
)

foreach ($rel in $requiredPaths) {
  CheckPath $rel
}

CheckText "apps\master-system\web\routes\master\local-model\index.html" "Master System Local Model Boundary"
CheckText "apps\master-system\web\routes\master\local-model\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\local-model\index.html" "Local -> Master -> Lab -> Thor Approve -> Master -> Local Model"
CheckText "apps\master-system\web\routes\master\local-model\index.html" "No local model updates are built in this slice"
CheckText "apps\master-system\web\routes\master\local-model\index.html" "No model training is built in this slice"
CheckText "apps\master-system\web\routes\master\local-model\index.html" "No embeddings are built in this slice"
CheckText "apps\master-system\web\routes\master\local-model\index.html" "No memory writes are built in this slice"
CheckText "apps\master-system\web\routes\master\local-model\index.html" "No model calls are built in this slice"
CheckText "apps\master-system\web\routes\master\local-model\index.html" "platform-level, not Roadside-only"

CheckJsonText "apps\master-system\route-contracts\local-model-boundary-route.json" '"route": "/master/local-model"'
CheckJsonText "apps\master-system\route-contracts\local-model-boundary-route.json" '"status": "placeholder_shell"'
CheckJsonText "apps\master-system\route-contracts\local-model-boundary-route.json" '"visibility": "private_owner_developer_only"'
CheckJsonText "apps\master-system\route-contracts\local-model-boundary-route.json" '"local_model_updates_enabled": false'
CheckJsonText "apps\master-system\route-contracts\local-model-boundary-route.json" '"model_training_enabled": false'
CheckJsonText "apps\master-system\route-contracts\local-model-boundary-route.json" '"embeddings_enabled": false'
CheckJsonText "apps\master-system\route-contracts\local-model-boundary-route.json" '"vector_storage_enabled": false'
CheckJsonText "apps\master-system\route-contracts\local-model-boundary-route.json" '"memory_writes_enabled": false'
CheckJsonText "apps\master-system\route-contracts\local-model-boundary-route.json" '"model_calls_enabled": false'
CheckJsonText "apps\master-system\route-contracts\local-model-boundary-route.json" '"automation_enabled": false'

CheckText "docs\architecture\local-model-boundary-placeholder.md" "/master/local-model"
CheckText "docs\architecture\local-model-boundary-placeholder.md" "No local model updates are built in this slice"
CheckText "docs\architecture\local-model-boundary-placeholder.md" "No model training is built in this slice"
CheckText "docs\architecture\local-model-boundary-placeholder.md" "No embeddings are built in this slice"
CheckText "docs\architecture\local-model-boundary-placeholder.md" "No memory writes are built in this slice"
CheckText "docs\policies\local-model-boundary-rules.md" "No local model updates are built in this slice"
CheckText "docs\policies\local-model-boundary-rules.md" "No training data ingestion is built in this slice"
CheckText "docs\architecture\ai-handoff-boundary-structure.md" "v010-p4-s7 Local Model Boundary Placeholder"

CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"local_model_boundary_placeholder"'
CheckJsonText "apps\master-system\dev-data\ai-handoff-boundary.json" '"route": "/master/local-model"'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"local_model_boundary_placeholder"'
CheckJsonText "apps\master-system\route-contracts\ai-handoff-boundary.json" '"local_model_updates_enabled": false'

CheckJsonText "full-roadmap.json" '"last_approved_slice": "v010-p4-s6"'
CheckJsonText "full-roadmap.json" '"current_slice": "v010-p4-s7"'
CheckJsonText "full-roadmap.json" '"next_slice": "v010-p4-s8"'
CheckJsonText "full-roadmap.json" '"local_model_boundary_route_contract": "apps/master-system/route-contracts/local-model-boundary-route.json"'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}
