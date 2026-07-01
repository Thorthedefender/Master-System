# Latest active slice packaged: v015-p3-s8
$ErrorActionPreference = "Stop"

Write-Host "Master System smoke check"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Write-Host "Repo root: repository root resolved from scripts directory"
Write-Host "Active slice: v015-p3-s8"
Write-Host "Last approved slice: v015-p3-s7"
Write-Host "Next owner-gated slice: none - v015 lock review final; next version requires explicit Thor request"

$issues = 0

function Pass($msg) {
  Write-Host "PASS: $msg"
}

function Fail($msg) {
  Write-Host "FAIL: $msg"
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

function CheckNotPath($rel) {
  $path = Join-Path $RepoRoot $rel
  if (Test-Path $path) {
    Fail "$rel should not exist"
  } else {
    Pass "$rel absent as expected"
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

function CheckJsonValid($rel) {
  $path = Join-Path $RepoRoot $rel
  if (-not (Test-Path $path)) {
    Fail "$rel missing"
    return
  }
  try {
    $raw = Get-Content $path -Raw
    $null = $raw | ConvertFrom-Json
    Pass "$rel valid JSON"
  } catch {
    Fail "$rel is not valid JSON"
  }
}

Write-Host ""
Write-Host "Smoke boundary"
CheckText "docs\smoke\v010-p7-s1-smoke-check.md" "Static repository smoke check only"
CheckText "docs\smoke\v010-p7-s1-smoke-check.md" "No runtime server is started in this slice"
CheckText "docs\smoke\v010-p7-s1-smoke-check.md" "No API listener is started in this slice"
CheckText "docs\smoke\v010-p7-s1-smoke-check.md" "No network call is made in this slice"
CheckText "docs\smoke\v010-p7-s1-smoke-check.md" "No dangerous automation is built in this slice"
CheckText "docs\smoke\v010-p7-s2-smoke-evidence.md" "v010-p7-s2 - Record evidence"
CheckText "docs\smoke\v010-p7-s2-smoke-evidence.md" "Smoke evidence recorded"
CheckText "docs\smoke\v010-p7-s2-smoke-evidence.md" "No runtime server is started in this slice"
CheckText "docs\smoke\v010-p7-s2-smoke-evidence.md" "No network call is made in this slice"
CheckText "docs\tracking\missing-deferred-tracker.md" "v010-p7-s3 - Review missing/deferred tracker"
CheckText "docs\tracking\missing-deferred-tracker.md" "A listed item is not permission to build it"
CheckText "docs\tracking\missing-deferred-tracker.md" "No missing or deferred item is being built in this slice"
CheckText "docs\tracking\missing-deferred-tracker.md" "No dangerous automation is built in this slice"
CheckText "docs\smoke\v010-p7-s3-missing-deferred-review.md" "Missing/deferred tracker reviewed"
CheckText "docs\smoke\v010-p7-s3-missing-deferred-review.md" "No phase extension is approved by this slice"
CheckText "docs\governance\thor-approval-gate.md" "v010-p7-s4 - Thor approval gate"
CheckText "docs\governance\thor-approval-gate.md" "Thor approval is required before moving from one owner-gated slice to the next"
CheckText "docs\governance\thor-approval-gate.md" "Approval must be explicit from Thor"
CheckText "docs\governance\thor-approval-gate.md" "Passing smoke checks must not approve work by themselves"
CheckText "docs\governance\thor-approval-gate.md" "No runtime approval engine is built in this slice"
CheckText "docs\governance\thor-approval-gate.md" "No dangerous automation is built in this slice"
CheckText "docs\smoke\v010-p7-s4-thor-approval-gate-review.md" "Thor approval gate reviewed"
CheckText "docs\smoke\v010-p7-s4-thor-approval-gate-review.md" "No automated gate enforcement is built in this slice"
CheckText "docs\releases\v0.1.0-release-gate.md" "v010-p7-s5 - Tag/release v0.1.0 only after approval"
CheckText "docs\releases\v0.1.0-release-gate.md" "Do not create a Git tag in this slice"
CheckText "docs\releases\v0.1.0-release-gate.md" "Do not publish a release in this slice"
CheckText "docs\releases\v0.1.0-release-gate.md" "Do not push to GitHub in this slice"
CheckText "docs\releases\v0.1.0-release-gate.md" "Do not deploy anything in this slice"
CheckText "docs\releases\v0.1.0-release-gate.md" "APPROVED: create v0.1.0 tag/release"
CheckText "docs\releases\v0.1.0-tag-release-plan.md" "Those commands are not run by this slice"
CheckText "docs\releases\v0.1.0-tag-release-plan.md" "Those commands are not automated by this slice"
CheckText "docs\smoke\v010-p7-s5-release-gate-review.md" "Release gate reviewed"
CheckText "docs\smoke\v010-p7-s5-release-gate-review.md" "No Git tag is created in this slice"
CheckText "docs\governance\phase-7-approval-lock.md" "v010-p7-s6 - Phase 7 approval lock"
CheckText "docs\governance\phase-7-approval-lock.md" "Phase 7 is complete through v010-p7-s5"
CheckText "docs\governance\phase-7-approval-lock.md" "Phase 7 is not extended in this slice"
CheckText "docs\governance\phase-7-approval-lock.md" "v010-p7-s5 approved the release gate documentation only"
CheckText "docs\governance\phase-7-approval-lock.md" "v0.1.0 is not released by this lock slice"
CheckText "docs\governance\phase-7-approval-lock.md" "APPROVED: create v0.1.0 tag/release"
CheckText "docs\governance\phase-7-approval-lock.md" "No Git tag is created in this slice"
CheckText "docs\governance\phase-7-approval-lock.md" "No release is published in this slice"
CheckText "docs\governance\phase-7-approval-lock.md" "No push to GitHub is performed in this slice"
CheckText "docs\governance\phase-7-approval-lock.md" "No deployment is performed in this slice"
CheckText "docs\governance\phase-7-approval-lock.md" "No dangerous automation is built in this slice"
CheckText "docs\reviews\v0.1.0-doc-review.md" "v011-p0-s1 - Review v0.1.0 docs"
CheckText "docs\reviews\v0.1.0-doc-review.md" "v0.1.0 docs reviewed"
CheckText "docs\reviews\v0.1.0-doc-review.md" "v0.1.0 is not released in this slice"
CheckText "docs\reviews\v0.1.0-doc-review.md" "No Git tag is created in this slice"
CheckText "docs\reviews\v0.1.0-doc-review.md" "No dangerous automation is built in this slice"
CheckText "docs\smoke\v011-p0-s1-doc-review-check.md" "v0.1.0 docs reviewed"
CheckText "docs\smoke\v011-p0-s1-doc-review-check.md" "Phase 7 approval lock is carried forward as approved"
CheckText "docs\reviews\v0.1.0-wording-gaps.md" "v011-p0-s2 - Identify wording gaps"
CheckText "docs\reviews\v0.1.0-wording-gaps.md" "Wording gaps identified"
CheckText "docs\reviews\v0.1.0-wording-gaps.md" "No wording fixes are applied in this slice"
CheckText "docs\reviews\v0.1.0-wording-gaps.md" "No phase extension is approved by this slice"
CheckText "docs\reviews\v0.1.0-wording-gaps.md" "v0.1.0 is not released in this slice"
CheckText "docs\reviews\v0.1.0-wording-gaps.md" "No dangerous automation is built in this slice"
CheckText "docs\smoke\v011-p0-s2-wording-gaps-check.md" "Wording gaps identified"
CheckText "docs\smoke\v011-p0-s2-wording-gaps-check.md" "No wording fixes are applied in this slice"
CheckText "docs\reviews\platform-level-naming-confirmation.md" "v011-p0-s3 - Confirm platform-level naming"
CheckText "docs\reviews\platform-level-naming-confirmation.md" "Market Manager Platform is the overall platform/family name"
CheckText "docs\reviews\platform-level-naming-confirmation.md" "Master System is platform-level, not Roadside-only"
CheckText "docs\reviews\platform-level-naming-confirmation.md" "Roadside Market Manager is the first app inside the Market Manager Platform family"
CheckText "docs\reviews\platform-level-naming-confirmation.md" "Roadside Market Manager is not the whole platform"
CheckText "docs\reviews\platform-level-naming-confirmation.md" "No naming fixes are applied in this slice"
CheckText "docs\reviews\platform-level-naming-confirmation.md" "No file renames are applied in this slice"
CheckText "docs\reviews\platform-level-naming-confirmation.md" "No dangerous automation is built in this slice"
CheckText "docs\smoke\v011-p0-s3-platform-naming-check.md" "Platform-level naming confirmed"
CheckText "docs\reviews\no-roadside-only-wording-confirmation.md" "v011-p0-s4 - Confirm no Roadside-only wording"
CheckText "docs\reviews\no-roadside-only-wording-confirmation.md" "No Roadside-only Master System wording confirmed"
CheckText "docs\reviews\no-roadside-only-wording-confirmation.md" "Master System must be described as platform-level"
CheckText "docs\reviews\no-roadside-only-wording-confirmation.md" "Master System must not be described as Roadside-only"
CheckText "docs\reviews\no-roadside-only-wording-confirmation.md" "Roadside Market Manager must not be described as the whole platform"
CheckText "docs\reviews\no-roadside-only-wording-confirmation.md" "No Roadside-only scope change is applied in this slice"
CheckText "docs\reviews\no-roadside-only-wording-confirmation.md" "No wording fixes are applied in this slice"
CheckText "docs\reviews\no-roadside-only-wording-confirmation.md" "No dangerous automation is built in this slice"
CheckText "docs\smoke\v011-p0-s4-no-roadside-only-check.md" "No Roadside-only Master System wording confirmed"
CheckText "docs\governance\v011-p0-thor-approval-to-begin.md" "v011-p0-s5 - Thor approval to begin"
CheckText "docs\governance\v011-p0-thor-approval-to-begin.md" "Thor approval is required before beginning the next v011 phase"
CheckText "docs\governance\v011-p0-thor-approval-to-begin.md" "Passing checks alone does not begin the next phase"
CheckText "docs\governance\v011-p0-thor-approval-to-begin.md" "The next phase does not begin automatically"
CheckText "docs\governance\v011-p0-thor-approval-to-begin.md" "v0.1.0 is not released in this slice"
CheckText "docs\governance\v011-p0-thor-approval-to-begin.md" "No dangerous automation is built in this slice"
CheckText "docs\smoke\v011-p0-s5-thor-approval-to-begin-check.md" "Thor approval to begin gate recorded"
CheckText "docs\smoke\v011-p0-s5-thor-approval-to-begin-check.md" "No runtime behavior is built in this slice"
CheckText "README.md" "## v011-p1-s1 README Update"
CheckText "README.md" "Master System is Thor's private owner/developer-only command system for the Market Manager Platform"
CheckText "README.md" "Master System is platform-level, not Roadside-only"
CheckText "README.md" "Roadside Market Manager is not the whole platform"
CheckText "README.md" "v0.1.0 is not released in this slice"
CheckText "README.md" "The current foundation does not contain a runtime server"
CheckText "README.md" "The current foundation does not contain an API listener"
CheckText "README.md" "The current foundation does not contain AI execution"
CheckText "README.md" "Passing checks alone does not approve work"
CheckText "README.md" "The next phase does not begin automatically"
CheckText "docs\reviews\v011-p1-s1-readme-update-review.md" "README updated"
CheckText "docs\reviews\v011-p1-s1-readme-update-review.md" "No dangerous automation is built in this slice"
CheckText "docs\smoke\v011-p1-s1-readme-update-check.md" "README updated"
CheckText "docs\architecture\master-system-overview.md" "## v011-p1-s2 Architecture Update"
CheckText "docs\architecture\master-system-overview.md" "Master System remains platform-level, not Roadside-only"
CheckText "docs\architecture\environment-boundaries.md" "Development and live environments remain separated"
CheckText "docs\architecture\client-server-boundary.md" "No runtime server is built"
CheckText "docs\architecture\client-server-boundary.md" "No API listener is built"
CheckText "docs\architecture\data-boundary.md" "No database is built"
CheckText "docs\architecture\safety-and-approval-boundary.md" "Passing checks alone does not approve work"
CheckText "docs\architecture\edge-watchdog-boundary.md" "No monitoring runtime is built"
CheckText "docs\architecture\master-ai-planned-architecture.md" "No Master AI execution is built"
CheckText "docs\architecture\lab-ai-planned-architecture.md" "No Lab AI execution is built"
CheckText "docs\architecture\local-model-planned-architecture.md" "No local model is called"
CheckText "docs\architecture\ai-handoff-planned-architecture.md" "Local -> Master -> Lab -> Thor Approve -> Master -> Local Model"
CheckText "docs\architecture\ai-risk-and-rollback-planned-architecture.md" "No dangerous automation is built"
CheckText "docs\reviews\v011-p1-s2-architecture-update-review.md" "Architecture docs updated"
CheckText "docs\reviews\v011-p1-s2-architecture-update-review.md" "No dangerous automation is built in this slice"
CheckText "docs\smoke\v011-p1-s2-architecture-update-check.md" "Architecture docs updated"
CheckText "docs\ai\master-ai-boundary.md" "Master AI must not approve itself"
CheckText "docs\ai\master-ai-boundary.md" "No Master AI execution is built"
CheckText "docs\ai\lab-ai-boundary.md" "Lab AI must not approve itself"
CheckText "docs\ai\lab-ai-boundary.md" "No Lab AI execution is built"
CheckText "docs\ai\local-model-boundary.md" "Local models must not be silently changed"
CheckText "docs\ai\local-model-boundary.md" "No local model is updated"
CheckText "docs\ai\ai-handoff-boundary.md" "Local -> Master -> Lab -> Thor Approve -> Master -> Local Model"
CheckText "docs\ai\ai-handoff-boundary.md" "Thor approval is required before Master can update Local Model"
CheckText "docs\ai\ai-risk-rollback-boundary.md" "AI changes must be reversible before live use"
CheckText "docs\ai\ai-risk-rollback-boundary.md" "No dangerous automation is built"
CheckText "docs\architecture\master-ai-planned-architecture.md" "No Master AI execution is built in this slice"
CheckText "docs\architecture\lab-ai-planned-architecture.md" "No Lab AI execution is built in this slice"
CheckText "docs\architecture\local-model-planned-architecture.md" "No local model is updated in this slice"
CheckText "docs\reviews\v011-p1-s3-ai-docs-update-review.md" "AI docs updated"
CheckText "docs\reviews\v011-p1-s3-ai-docs-update-review.md" "No dangerous automation is built in this slice"
CheckText "docs\smoke\v011-p1-s3-ai-docs-update-check.md" "AI docs updated"
CheckText "docs\architecture\edge-watchdog-boundary.md" "## v011-p1-s4 Edge Node Documentation Update"
CheckText "docs\architecture\edge-watchdog-boundary.md" "master-edge-node-01 is not the Master System"
CheckText "docs\architecture\edge-watchdog-boundary.md" "No monitoring runtime is built in this slice"
CheckText "docs\edge\edge-node-boundary.md" "Edge node work is planned only"
CheckText "docs\edge\edge-node-boundary.md" "No edge watchdog runtime is built"
CheckText "docs\edge\master-edge-node-01-boundary.md" "master-edge-node-01 is not the Master System"
CheckText "docs\edge\master-edge-node-01-boundary.md" "Raspberry Pi 2 candidate"
CheckText "docs\edge\master-edge-node-01-boundary.md" "No Pi service is built"
CheckText "docs\edge\outage-alert-boundary.md" "Master System down detection must not rely only on the Master System"
CheckText "docs\edge\outage-alert-boundary.md" "No alert runtime is built"
CheckText "docs\edge\restart-and-self-healing-boundary.md" "No restart service is built"
CheckText "docs\edge\restart-and-self-healing-boundary.md" "No self-healing service is built"
CheckText "docs\reviews\v011-p1-s4-edge-node-docs-update-review.md" "Edge node docs updated"
CheckText "docs\reviews\v011-p1-s4-edge-node-docs-update-review.md" "No dangerous automation is built in this slice"
CheckText "docs\smoke\v011-p1-s4-edge-node-docs-update-check.md" "Edge node docs updated"
CheckText "docs\roadmap\v011-roadmap-docs-update.md" "v011-p1-s5 - Update roadmap docs"
CheckText "docs\roadmap\v011-roadmap-docs-update.md" "Roadmap docs are source-of-truth planning docs, not runtime behavior"
CheckText "docs\roadmap\v011-roadmap-docs-update.md" "Roadmap entries are not permission to build"
CheckText "docs\roadmap\v011-roadmap-docs-update.md" "Next slices do not begin automatically"
CheckText "docs\roadmap\v011-roadmap-docs-update.md" "v0.1.0 is not released in this slice"
CheckText "docs\roadmap\v011-roadmap-docs-update.md" "No runtime server is built in this slice"
CheckText "docs\roadmap\v011-roadmap-docs-update.md" "No API listener is built in this slice"
CheckText "docs\roadmap\v011-roadmap-docs-update.md" "No AI execution is built in this slice"
CheckText "docs\roadmap\v011-roadmap-docs-update.md" "No edge watchdog runtime is built in this slice"
CheckText "docs\roadmap\v011-roadmap-docs-update.md" "No dangerous automation is built in this slice"
CheckText "docs\reviews\v011-p1-s5-roadmap-docs-update-review.md" "Roadmap docs updated"
CheckText "docs\reviews\v011-p1-s5-roadmap-docs-update-review.md" "No dangerous automation is built in this slice"
CheckText "docs\smoke\v011-p1-s5-roadmap-docs-update-check.md" "Roadmap docs updated"
CheckText "docs\governance\v011-p1-phase-1-approval-lock.md" "v011-p1-s6 - Phase 1 approval lock"
CheckText "docs\governance\v011-p1-phase-1-approval-lock.md" "v011-p1 is locked complete through v011-p1-s5"
CheckText "docs\governance\v011-p1-phase-1-approval-lock.md" "The next phase does not begin automatically"
CheckText "docs\governance\v011-p1-phase-1-approval-lock.md" "v0.1.0 is not released in this slice"
CheckText "docs\governance\v011-p1-phase-1-approval-lock.md" "No runtime server is built in this slice"
CheckText "docs\governance\v011-p1-phase-1-approval-lock.md" "No API listener is built in this slice"
CheckText "docs\governance\v011-p1-phase-1-approval-lock.md" "No AI execution is built in this slice"
CheckText "docs\governance\v011-p1-phase-1-approval-lock.md" "No edge watchdog runtime is built in this slice"
CheckText "docs\governance\v011-p1-phase-1-approval-lock.md" "No dangerous automation is built in this slice"
CheckText "docs\reviews\v011-p1-s6-phase-1-approval-lock-review.md" "Phase 1 approval lock recorded"
CheckText "docs\smoke\v011-p1-s6-phase-1-approval-lock-check.md" "v011-p1 Phase 1 approval lock recorded"
CheckText "docs\smoke\v011-p2-s1-doc-smoke-check-plan.md" "v011-p2-s1 - Run doc smoke checks"
CheckText "docs\smoke\v011-p2-s1-doc-smoke-check-plan.md" "Doc smoke checks are ready for Thor to run"
CheckText "docs\smoke\v011-p2-s1-doc-smoke-check-plan.md" "No runtime server is built in this slice"
CheckText "docs\smoke\v011-p2-s1-doc-smoke-check-plan.md" "No API listener is built in this slice"
CheckText "docs\smoke\v011-p2-s1-doc-smoke-check-plan.md" "No AI execution is built in this slice"
CheckText "docs\smoke\v011-p2-s1-doc-smoke-check-plan.md" "No edge watchdog runtime is built in this slice"
CheckText "docs\smoke\v011-p2-s1-doc-smoke-check-plan.md" "No dangerous automation is built in this slice"
CheckText "docs\reviews\v011-p2-s1-doc-smoke-check-review.md" "Doc smoke check plan recorded"
CheckText "docs\smoke\v011-p2-s1-doc-smoke-check.md" "Doc smoke check wrapper added"
CheckText "docs\validation\v011-p2-s2-missing-text-fixes-record.md" "v011-p2-s2 - Record missing text fixes"
CheckText "docs\validation\v011-p2-s2-missing-text-fixes-record.md" "No blocking missing text fix is applied in this slice"
CheckText "docs\validation\v011-p2-s2-missing-text-fixes-record.md" "No broad documentation rewrite is applied in this slice"
CheckText "docs\validation\v011-p2-s2-missing-text-fixes-record.md" "Missing text fixes must be small, explicit, reviewable, and owner-approved"
CheckText "docs\validation\v011-p2-s2-missing-text-fixes-record.md" "Roadside Market Manager is not the whole platform"
CheckText "docs\validation\v011-p2-s2-missing-text-fixes-record.md" "No runtime server is built in this slice"
CheckText "docs\validation\v011-p2-s2-missing-text-fixes-record.md" "No API listener is built in this slice"
CheckText "docs\validation\v011-p2-s2-missing-text-fixes-record.md" "No AI execution is built in this slice"
CheckText "docs\validation\v011-p2-s2-missing-text-fixes-record.md" "No edge watchdog runtime is built in this slice"
CheckText "docs\validation\v011-p2-s2-missing-text-fixes-record.md" "No dangerous automation is built in this slice"
CheckText "docs\reviews\v011-p2-s2-missing-text-fixes-review.md" "Missing-text-fix boundary recorded"
CheckText "docs\smoke\v011-p2-s2-missing-text-fixes-check.md" "Missing-text-fix boundary recorded"
CheckText "docs\acceptance-tests\v011-owner-acceptance-checklist.md" "v011-p2-s3 - Update acceptance checklist"
CheckText "docs\acceptance-tests\v011-owner-acceptance-checklist.md" "Owner acceptance must be explicit"
CheckText "docs\acceptance-tests\v011-owner-acceptance-checklist.md" "Passing checks alone does not approve release"
CheckText "docs\acceptance-tests\v011-owner-acceptance-checklist.md" "This slice does not accept v0.1.0 release"
CheckText "docs\acceptance-tests\v011-owner-acceptance-checklist.md" "No runtime server is built in this slice"
CheckText "docs\acceptance-tests\v011-owner-acceptance-checklist.md" "No API listener is built in this slice"
CheckText "docs\acceptance-tests\v011-owner-acceptance-checklist.md" "No AI execution is built in this slice"
CheckText "docs\acceptance-tests\v011-owner-acceptance-checklist.md" "No edge watchdog runtime is built in this slice"
CheckText "docs\acceptance-tests\v011-owner-acceptance-checklist.md" "No dangerous automation is built in this slice"
CheckText "docs\reviews\v011-p2-s3-acceptance-checklist-review.md" "Owner acceptance checklist updated"
CheckText "docs\smoke\v011-p2-s3-acceptance-checklist-check.md" "Owner acceptance checklist updated"
CheckText "docs\evidence\v011-p2-s4-release-evidence-record.md" "v011-p2-s4 - Record release evidence"
CheckText "docs\evidence\v011-p2-s4-release-evidence-record.md" "v0.1.0 is not released in this slice"
CheckText "docs\evidence\v011-p2-s4-release-evidence-record.md" "No Git tag is created in this slice"
CheckText "docs\evidence\v011-p2-s4-release-evidence-record.md" "No release is published in this slice"
CheckText "docs\evidence\v011-p2-s4-release-evidence-record.md" "No deployment is performed in this slice"
CheckText "docs\evidence\v011-p2-s4-release-evidence-record.md" "Passing checks alone does not approve release"
CheckText "docs\evidence\v011-p2-s4-release-evidence-record.md" "Release evidence must not be confused with release execution"
CheckText "docs\evidence\v011-p2-s4-release-evidence-record.md" "No runtime server is built in this slice"
CheckText "docs\evidence\v011-p2-s4-release-evidence-record.md" "No API listener is built in this slice"
CheckText "docs\evidence\v011-p2-s4-release-evidence-record.md" "No AI execution is built in this slice"
CheckText "docs\evidence\v011-p2-s4-release-evidence-record.md" "No dangerous automation is built in this slice"
CheckText "docs\reviews\v011-p2-s4-release-evidence-review.md" "Release evidence record created"
CheckText "docs\smoke\v011-p2-s4-release-evidence-check.md" "Release evidence record created"
CheckText "docs\governance\v011-p2-s5-thor-approval-gate.md" "v011-p2-s5 - Thor approval gate"
CheckText "docs\governance\v011-p2-s5-thor-approval-gate.md" "APPROVED: v011-p2-s5"
CheckText "docs\governance\v011-p2-s5-thor-approval-gate.md" "Passing checks alone does not approve this gate"
CheckText "docs\governance\v011-p2-s5-thor-approval-gate.md" "This slice does not approve v0.1.0 release"
CheckText "docs\governance\v011-p2-s5-thor-approval-gate.md" "v0.1.0 is not released in this slice"
CheckText "docs\governance\v011-p2-s5-thor-approval-gate.md" "No Git tag is created in this slice"
CheckText "docs\governance\v011-p2-s5-thor-approval-gate.md" "No release is published in this slice"
CheckText "docs\governance\v011-p2-s5-thor-approval-gate.md" "No deployment is performed in this slice"
CheckText "docs\governance\v011-p2-s5-thor-approval-gate.md" "No runtime server is built in this slice"
CheckText "docs\governance\v011-p2-s5-thor-approval-gate.md" "No API listener is built in this slice"
CheckText "docs\governance\v011-p2-s5-thor-approval-gate.md" "No AI execution is built in this slice"
CheckText "docs\governance\v011-p2-s5-thor-approval-gate.md" "No dangerous automation is built in this slice"
CheckText "docs\reviews\v011-p2-s5-thor-approval-gate-review.md" "Thor approval gate recorded"
CheckText "docs\smoke\v011-p2-s5-thor-approval-gate-check.md" "Thor approval gate recorded"
CheckText "docs\governance\v011-p2-phase-2-approval-lock.md" "v011-p2-s6 - Phase 2 approval lock"
CheckText "docs\governance\v011-p2-phase-2-approval-lock.md" "v011-p2 is locked complete through v011-p2-s5"
CheckText "docs\governance\v011-p2-phase-2-approval-lock.md" "The next phase does not begin automatically"
CheckText "docs\governance\v011-p2-phase-2-approval-lock.md" "v0.1.0 is not released in this slice"
CheckText "docs\governance\v011-p2-phase-2-approval-lock.md" "No Git tag is created in this slice"
CheckText "docs\governance\v011-p2-phase-2-approval-lock.md" "No release is published in this slice"
CheckText "docs\governance\v011-p2-phase-2-approval-lock.md" "No deployment is performed in this slice"
CheckText "docs\governance\v011-p2-phase-2-approval-lock.md" "No runtime server is built in this slice"
CheckText "docs\governance\v011-p2-phase-2-approval-lock.md" "No API listener is built in this slice"
CheckText "docs\governance\v011-p2-phase-2-approval-lock.md" "No AI execution is built in this slice"
CheckText "docs\governance\v011-p2-phase-2-approval-lock.md" "No dangerous automation is built in this slice"
CheckText "docs\reviews\v011-p2-s6-phase-2-approval-lock-review.md" "Phase 2 approval lock recorded"
CheckText "docs\smoke\v011-p2-s6-phase-2-approval-lock-check.md" "v011-p2 Phase 2 approval lock recorded"
CheckText "docs\placeholder-pages\v012-p0-s1-placeholder-pages-review.md" "v012-p0-s1 - Review all placeholder pages"
CheckText "docs\placeholder-pages\v012-p0-s1-placeholder-pages-review.md" "This slice does not implement pages"
CheckText "docs\placeholder-pages\v012-p0-s1-placeholder-pages-review.md" "A placeholder page review is not permission to build the page"
CheckText "docs\placeholder-pages\v012-p0-s1-placeholder-pages-review.md" "No placeholder page is implemented in this slice"
CheckText "docs\placeholder-pages\v012-p0-s1-placeholder-pages-review.md" "No UI runtime behavior is added in this slice"
CheckText "docs\placeholder-pages\v012-p0-s1-placeholder-pages-review.md" "No API route is added in this slice"
CheckText "docs\placeholder-pages\v012-p0-s1-placeholder-pages-review.md" "No runtime server is built in this slice"
CheckText "docs\placeholder-pages\v012-p0-s1-placeholder-pages-review.md" "No API listener is built in this slice"
CheckText "docs\placeholder-pages\v012-p0-s1-placeholder-pages-review.md" "No AI execution is built in this slice"
CheckText "docs\placeholder-pages\v012-p0-s1-placeholder-pages-review.md" "No dangerous automation is built in this slice"
CheckText "docs\reviews\v012-p0-s1-placeholder-pages-review-summary.md" "Placeholder page review track started"
CheckText "docs\smoke\v012-p0-s1-placeholder-pages-review-check.md" "Placeholder page review track started"
CheckText "docs\placeholder-pages\v012-p0-s2-placeholder-page-gaps-record.md" "v012-p0-s2 - Record placeholder page gaps"
CheckText "docs\placeholder-pages\v012-p0-s2-placeholder-page-gaps-record.md" "Manifest JSON files are kept under"
CheckText "docs\placeholder-pages\v012-p0-s2-placeholder-page-gaps-record.md" "This slice does not add a new root-level manifest JSON file"
CheckText "docs\placeholder-pages\v012-p0-s2-placeholder-page-gaps-record.md" "A placeholder gap record is not permission to build"
CheckText "docs\placeholder-pages\v012-p0-s2-placeholder-page-gaps-record.md" "No placeholder page is implemented in this slice"
CheckText "docs\placeholder-pages\v012-p0-s2-placeholder-page-gaps-record.md" "No UI runtime behavior is added in this slice"
CheckText "docs\placeholder-pages\v012-p0-s2-placeholder-page-gaps-record.md" "No API route is added in this slice"
CheckText "docs\placeholder-pages\v012-p0-s2-placeholder-page-gaps-record.md" "No runtime server is built in this slice"
CheckText "docs\placeholder-pages\v012-p0-s2-placeholder-page-gaps-record.md" "No API listener is built in this slice"
CheckText "docs\placeholder-pages\v012-p0-s2-placeholder-page-gaps-record.md" "No AI execution is built in this slice"
CheckText "docs\placeholder-pages\v012-p0-s2-placeholder-page-gaps-record.md" "No dangerous automation is built in this slice"
CheckText "docs\reviews\v012-p0-s2-placeholder-page-gaps-review.md" "Placeholder page gaps record created"
CheckText "docs\smoke\v012-p0-s2-placeholder-page-gaps-check.md" "Placeholder page gaps record created"
CheckText "docs\governance\v012-p0-s3-owner-decision-gate.md" "v012-p0-s3 - Owner decision gate"
CheckText "docs\governance\v012-p0-s3-owner-decision-gate.md" "APPROVED: v012-p0-s3"
CheckText "docs\governance\v012-p0-s3-owner-decision-gate.md" "Passing checks alone does not approve this gate"
CheckText "docs\governance\v012-p0-s3-owner-decision-gate.md" "No direction begins automatically"
CheckText "docs\governance\v012-p0-s3-owner-decision-gate.md" "This slice does not approve placeholder page implementation"
CheckText "docs\governance\v012-p0-s3-owner-decision-gate.md" "This slice does not add a new root-level manifest JSON file"
CheckText "docs\governance\v012-p0-s3-owner-decision-gate.md" "No placeholder page is implemented in this slice"
CheckText "docs\governance\v012-p0-s3-owner-decision-gate.md" "No UI runtime behavior is added in this slice"
CheckText "docs\governance\v012-p0-s3-owner-decision-gate.md" "No API route is added in this slice"
CheckText "docs\governance\v012-p0-s3-owner-decision-gate.md" "No runtime server is built in this slice"
CheckText "docs\governance\v012-p0-s3-owner-decision-gate.md" "No API listener is built in this slice"
CheckText "docs\governance\v012-p0-s3-owner-decision-gate.md" "No AI execution is built in this slice"
CheckText "docs\governance\v012-p0-s3-owner-decision-gate.md" "No dangerous automation is built in this slice"
CheckText "docs\reviews\v012-p0-s3-owner-decision-gate-review.md" "Owner decision gate recorded"
CheckText "docs\smoke\v012-p0-s3-owner-decision-gate-check.md" "Owner decision gate recorded"
CheckText "docs\automation\v012-p0-s4-disabled-automation-warnings.md" "v012-p0-s4 - Confirm disabled automation warnings"
CheckText "docs\automation\v012-p0-s4-disabled-automation-warnings.md" "Automation disabled."
CheckText "docs\automation\v012-p0-s4-disabled-automation-warnings.md" "No live action is performed."
CheckText "docs\automation\v012-p0-s4-disabled-automation-warnings.md" "Owner approval required before enabling this behavior."
CheckText "docs\automation\v012-p0-s4-disabled-automation-warnings.md" "This slice does not enable automation"
CheckText "docs\automation\v012-p0-s4-disabled-automation-warnings.md" "No automation is enabled in this slice"
CheckText "docs\automation\v012-p0-s4-disabled-automation-warnings.md" "No dangerous automation is built in this slice"
CheckText "docs\automation\v012-p0-s4-disabled-automation-warnings.md" "No service restart is built in this slice"
CheckText "docs\automation\v012-p0-s4-disabled-automation-warnings.md" "No self-healing is built in this slice"
CheckText "docs\automation\v012-p0-s4-disabled-automation-warnings.md" "This slice does not add a new root-level manifest JSON file"
CheckText "docs\automation\v012-p0-s4-disabled-automation-warnings.md" "No placeholder page is implemented in this slice"
CheckText "docs\automation\v012-p0-s4-disabled-automation-warnings.md" "No API route is added in this slice"
CheckText "docs\automation\v012-p0-s4-disabled-automation-warnings.md" "No runtime server is built in this slice"
CheckText "docs\automation\v012-p0-s4-disabled-automation-warnings.md" "No API listener is built in this slice"
CheckText "docs\automation\v012-p0-s4-disabled-automation-warnings.md" "No AI execution is built in this slice"
CheckText "docs\reviews\v012-p0-s4-disabled-automation-warnings-review.md" "Disabled automation warnings confirmed"
CheckText "docs\smoke\v012-p0-s4-disabled-automation-warnings-check.md" "Disabled automation warnings confirmed"
CheckText "docs\governance\v012-p0-s5-thor-approval-to-begin.md" "v012-p0-s5 - Thor approval to begin"
CheckText "docs\governance\v012-p0-s5-thor-approval-to-begin.md" "APPROVED: v012-p0-s5"
CheckText "docs\governance\v012-p0-s5-thor-approval-to-begin.md" "Passing checks alone does not begin the next phase"
CheckText "docs\governance\v012-p0-s5-thor-approval-to-begin.md" "This slice does not begin implementation automatically"
CheckText "docs\governance\v012-p0-s5-thor-approval-to-begin.md" "This slice does not approve placeholder page implementation"
CheckText "docs\governance\v012-p0-s5-thor-approval-to-begin.md" "This slice does not add a new root-level manifest JSON file"
CheckText "docs\governance\v012-p0-s5-thor-approval-to-begin.md" "No automation is enabled in this slice"
CheckText "docs\governance\v012-p0-s5-thor-approval-to-begin.md" "No dangerous automation is built in this slice"
CheckText "docs\governance\v012-p0-s5-thor-approval-to-begin.md" "No placeholder page is implemented in this slice"
CheckText "docs\governance\v012-p0-s5-thor-approval-to-begin.md" "No UI runtime behavior is added in this slice"
CheckText "docs\governance\v012-p0-s5-thor-approval-to-begin.md" "No API route is added in this slice"
CheckText "docs\governance\v012-p0-s5-thor-approval-to-begin.md" "No runtime server is built in this slice"
CheckText "docs\governance\v012-p0-s5-thor-approval-to-begin.md" "No API listener is built in this slice"
CheckText "docs\governance\v012-p0-s5-thor-approval-to-begin.md" "No AI execution is built in this slice"
CheckText "docs\reviews\v012-p0-s5-thor-approval-to-begin-review.md" "Thor approval-to-begin gate recorded"
CheckText "docs\smoke\v012-p0-s5-thor-approval-to-begin-check.md" "Thor approval-to-begin gate recorded"
CheckText "docs\governance\v012-p0-phase-0-approval-lock.md" "v012-p0-s6 - Phase 0 approval lock"
CheckText "docs\governance\v012-p0-phase-0-approval-lock.md" "v012-p0 is locked complete through v012-p0-s5"
CheckText "docs\governance\v012-p0-phase-0-approval-lock.md" "The next phase does not begin automatically"
CheckText "docs\governance\v012-p0-phase-0-approval-lock.md" "This slice does not add a new root-level manifest JSON file"
CheckText "docs\governance\v012-p0-phase-0-approval-lock.md" "No next phase is started in this slice"
CheckText "docs\governance\v012-p0-phase-0-approval-lock.md" "No automation is enabled in this slice"
CheckText "docs\governance\v012-p0-phase-0-approval-lock.md" "No dangerous automation is built in this slice"
CheckText "docs\governance\v012-p0-phase-0-approval-lock.md" "No placeholder page is implemented in this slice"
CheckText "docs\governance\v012-p0-phase-0-approval-lock.md" "No UI runtime behavior is added in this slice"
CheckText "docs\governance\v012-p0-phase-0-approval-lock.md" "No API route is added in this slice"
CheckText "docs\governance\v012-p0-phase-0-approval-lock.md" "No runtime server is built in this slice"
CheckText "docs\governance\v012-p0-phase-0-approval-lock.md" "No API listener is built in this slice"
CheckText "docs\governance\v012-p0-phase-0-approval-lock.md" "No AI execution is built in this slice"
CheckText "docs\reviews\v012-p0-s6-phase-0-approval-lock-review.md" "Phase 0 approval lock recorded"
CheckText "docs\smoke\v012-p0-s6-phase-0-approval-lock-check.md" "Phase 0 approval lock recorded"
CheckText "docs\routes\v012-p1-s1-master-route-normalization.md" "v012-p1-s1 - Normalize /master routes"
CheckText "docs\routes\v012-p1-s1-master-route-normalization.md" "Canonical Route Prefix"
CheckText "docs\routes\v012-p1-s1-master-route-normalization.md" "/master"
CheckText "docs\routes\v012-p1-s1-master-route-normalization.md" "This slice does not start a runtime server"
CheckText "docs\routes\v012-p1-s1-master-route-normalization.md" "This slice does not add API routes"
CheckText "docs\routes\v012-p1-s1-master-route-normalization.md" "This slice does not connect live data"
CheckText "docs\routes\v012-p1-s1-master-route-normalization.md" "This slice does not enable automation"
CheckText "docs\routes\v012-p1-s1-master-route-normalization.md" "This slice does not add a new root-level manifest JSON file"
CheckText "docs\routes\v012-p1-s1-master-route-normalization.md" "No runtime server is built in this slice"
CheckText "docs\routes\v012-p1-s1-master-route-normalization.md" "No API listener is built in this slice"
CheckText "docs\routes\v012-p1-s1-master-route-normalization.md" "No API route is added in this slice"
CheckText "docs\routes\v012-p1-s1-master-route-normalization.md" "No live data is connected in this slice"
CheckText "docs\routes\v012-p1-s1-master-route-normalization.md" "No automation is enabled in this slice"
CheckText "docs\routes\v012-p1-s1-master-route-normalization.md" "No dangerous automation is built in this slice"
CheckText "docs\routes\v012-p1-s1-master-route-normalization.md" "No AI execution is built in this slice"
CheckText "docs\reviews\v012-p1-s1-master-route-normalization-review.md" "Master route normalization recorded"
CheckText "docs\smoke\v012-p1-s1-master-route-normalization-check.md" "Master route normalization recorded"
CheckText "docs\routes\v012-p1-s2-route-normalization-gaps.md" "v012-p1-s2 - Record route normalization gaps"
CheckText "docs\routes\v012-p1-s2-route-normalization-gaps.md" "A route gap record is not permission to build"
CheckText "docs\routes\v012-p1-s2-route-normalization-gaps.md" "A route gap record is not permission to add API routes"
CheckText "docs\routes\v012-p1-s2-route-normalization-gaps.md" "A route gap record is not permission to connect live data"
CheckText "docs\routes\v012-p1-s2-route-normalization-gaps.md" "A route gap record is not permission to enable automation"
CheckText "docs\routes\v012-p1-s2-route-normalization-gaps.md" "This slice does not add a new root-level manifest JSON file"
CheckText "docs\routes\v012-p1-s2-route-normalization-gaps.md" "No runtime server is built in this slice"
CheckText "docs\routes\v012-p1-s2-route-normalization-gaps.md" "No API listener is built in this slice"
CheckText "docs\routes\v012-p1-s2-route-normalization-gaps.md" "No API route is added in this slice"
CheckText "docs\routes\v012-p1-s2-route-normalization-gaps.md" "No live data is connected in this slice"
CheckText "docs\routes\v012-p1-s2-route-normalization-gaps.md" "No automation is enabled in this slice"
CheckText "docs\routes\v012-p1-s2-route-normalization-gaps.md" "No dangerous automation is built in this slice"
CheckText "docs\routes\v012-p1-s2-route-normalization-gaps.md" "No AI execution is built in this slice"
CheckText "docs\reviews\v012-p1-s2-route-normalization-gaps-review.md" "Route normalization gaps recorded"
CheckText "docs\smoke\v012-p1-s2-route-normalization-gaps-check.md" "Route normalization gaps recorded"
CheckText "docs\governance\v012-p1-s3-owner-decision-gate.md" "v012-p1-s3 - Owner decision gate"
CheckText "docs\governance\v012-p1-s3-owner-decision-gate.md" "APPROVED: v012-p1-s3"
CheckText "docs\governance\v012-p1-s3-owner-decision-gate.md" "Visible code begins after Thor approves a future implementation direction"
CheckText "docs\governance\v012-p1-s3-owner-decision-gate.md" "No direction begins automatically"
CheckText "docs\governance\v012-p1-s3-owner-decision-gate.md" "No visible-code implementation is started in this slice"
CheckText "docs\governance\v012-p1-s3-owner-decision-gate.md" "No runtime router is built in this slice"
CheckText "docs\governance\v012-p1-s3-owner-decision-gate.md" "No runtime server is built in this slice"
CheckText "docs\governance\v012-p1-s3-owner-decision-gate.md" "No API listener is built in this slice"
CheckText "docs\governance\v012-p1-s3-owner-decision-gate.md" "No API route is added in this slice"
CheckText "docs\governance\v012-p1-s3-owner-decision-gate.md" "No live data is connected in this slice"
CheckText "docs\governance\v012-p1-s3-owner-decision-gate.md" "No automation is enabled in this slice"
CheckText "docs\governance\v012-p1-s3-owner-decision-gate.md" "No dangerous automation is built in this slice"
CheckText "docs\reviews\v012-p1-s3-owner-decision-gate-review.md" "Owner decision gate recorded"
CheckText "docs\smoke\v012-p1-s3-owner-decision-gate-check.md" "Owner decision gate recorded"
CheckText "docs\governance\v012-p1-s4-expanded-build-depth-roadmap-rule.md" "v012-p1-s4 - Adopt expanded build-depth roadmap rule"
CheckText "docs\governance\v012-p1-s4-expanded-build-depth-roadmap-rule.md" "Original roadmap = strategic order"
CheckText "docs\governance\v012-p1-s4-expanded-build-depth-roadmap-rule.md" "Expanded phases and slices = tactical build depth"
CheckText "docs\governance\v012-p1-s4-expanded-build-depth-roadmap-rule.md" "Defining things alone does not build the thing"
CheckText "docs\governance\v012-p1-s4-expanded-build-depth-roadmap-rule.md" "Coding-heavy phase: 15-25+ slices"
CheckText "docs\governance\v012-p1-s4-expanded-build-depth-roadmap-rule.md" "Runtime/security/automation-heavy phase: 20-40+ slices"
CheckText "docs\governance\v012-p1-s4-expanded-build-depth-roadmap-rule.md" "Each roadmap version may add phases as needed"
CheckText "docs\governance\v012-p1-s4-expanded-build-depth-roadmap-rule.md" "A slice should not exist only as paperwork"
CheckText "docs\governance\v012-p1-s4-expanded-build-depth-roadmap-rule.md" "No visible-code implementation is started in this slice"
CheckText "docs\governance\v012-p1-s4-expanded-build-depth-roadmap-rule.md" "No runtime server is built in this slice"
CheckText "docs\governance\v012-p1-s4-expanded-build-depth-roadmap-rule.md" "No API route is added in this slice"
CheckText "docs\governance\v012-p1-s4-expanded-build-depth-roadmap-rule.md" "No live data is connected in this slice"
CheckText "docs\governance\v012-p1-s4-expanded-build-depth-roadmap-rule.md" "No automation is enabled in this slice"
CheckText "docs\reviews\v012-p1-s4-expanded-build-depth-roadmap-rule-review.md" "Expanded build-depth roadmap rule recorded"
CheckText "docs\smoke\v012-p1-s4-expanded-build-depth-roadmap-rule-check.md" "Expanded build-depth roadmap rule recorded"
CheckText "docs\roadmap\v012-p1-s5-first-visible-code-phase-candidates.md" "v012-p1-s5 - Map first visible-code phase candidates"
CheckText "docs\roadmap\v012-p1-s5-first-visible-code-phase-candidates.md" "v012-p2 - First Visible Static /master Build"
CheckText "docs\roadmap\v012-p1-s5-first-visible-code-phase-candidates.md" "v012-p2-s1 - First visible-code phase plan"
CheckText "docs\roadmap\v012-p1-s5-first-visible-code-phase-candidates.md" "No visible-code implementation is started in this slice"
CheckText "docs\roadmap\v012-p1-s5-first-visible-code-phase-candidates.md" "No runtime server is built in this slice"
CheckText "docs\roadmap\v012-p1-s5-first-visible-code-phase-candidates.md" "No API route is added in this slice"
CheckText "docs\roadmap\v012-p1-s5-first-visible-code-phase-candidates.md" "No live data is connected in this slice"
CheckText "docs\roadmap\v012-p1-s5-first-visible-code-phase-candidates.md" "No automation is enabled in this slice"
CheckText "docs\reviews\v012-p1-s5-visible-code-candidate-map-review.md" "First visible-code phase candidates mapped"
CheckText "docs\smoke\v012-p1-s5-visible-code-candidate-map-check.md" "First visible-code phase candidates mapped"
CheckText "docs\governance\v012-p1-phase-1-approval-lock.md" "v012-p1-s6 - Phase 1 approval lock"
CheckText "docs\governance\v012-p1-phase-1-approval-lock.md" "v012-p1 is locked complete through v012-p1-s5"
CheckText "docs\governance\v012-p1-phase-1-approval-lock.md" "v012-p2 - First Visible Static /master Build"
CheckText "docs\governance\v012-p1-phase-1-approval-lock.md" "v012-p2-s1 - First visible-code phase plan"
CheckText "docs\governance\v012-p1-phase-1-approval-lock.md" "The next phase does not begin automatically"
CheckText "docs\governance\v012-p1-phase-1-approval-lock.md" "No visible-code implementation is started in this slice"
CheckText "docs\governance\v012-p1-phase-1-approval-lock.md" "No runtime server is built in this slice"
CheckText "docs\governance\v012-p1-phase-1-approval-lock.md" "No API route is added in this slice"
CheckText "docs\governance\v012-p1-phase-1-approval-lock.md" "No live data is connected in this slice"
CheckText "docs\governance\v012-p1-phase-1-approval-lock.md" "No automation is enabled in this slice"
CheckText "docs\reviews\v012-p1-s6-phase-1-approval-lock-review.md" "Phase 1 approval lock recorded"
CheckText "docs\smoke\v012-p1-s6-phase-1-approval-lock-check.md" "Phase 1 approval lock recorded"
CheckText "docs\roadmap\v012-p2-s1-first-visible-code-phase-plan.md" "v012-p2-s1 - First visible-code phase plan"
CheckText "docs\roadmap\v012-p2-s1-first-visible-code-phase-plan.md" "v012-p2 - First Visible Static /master Build"
CheckText "docs\roadmap\v012-p2-s1-first-visible-code-phase-plan.md" "static/read-only/no-live-data visible code"
CheckText "docs\roadmap\v012-p2-s1-first-visible-code-phase-plan.md" "Master System Home"
CheckText "docs\roadmap\v012-p2-s1-first-visible-code-phase-plan.md" "Master Console Status"
CheckText "docs\roadmap\v012-p2-s1-first-visible-code-phase-plan.md" "Dev Console Progress"
CheckText "docs\roadmap\v012-p2-s1-first-visible-code-phase-plan.md" "v012-p2-s2 - Choose first /master screen target"
CheckText "docs\roadmap\v012-p2-s1-first-visible-code-phase-plan.md" "No visible code is added in this slice"
CheckText "docs\roadmap\v012-p2-s1-first-visible-code-phase-plan.md" "No visible-code implementation is started in this slice"
CheckText "docs\roadmap\v012-p2-s1-first-visible-code-phase-plan.md" "No runtime server is built in this slice"
CheckText "docs\roadmap\v012-p2-s1-first-visible-code-phase-plan.md" "No API route is added in this slice"
CheckText "docs\roadmap\v012-p2-s1-first-visible-code-phase-plan.md" "No live data is connected in this slice"
CheckText "docs\roadmap\v012-p2-s1-first-visible-code-phase-plan.md" "No automation is enabled in this slice"
CheckText "docs\reviews\v012-p2-s1-first-visible-code-phase-plan-review.md" "First visible-code phase plan recorded"
CheckText "docs\smoke\v012-p2-s1-first-visible-code-phase-plan-check.md" "First visible-code phase plan recorded"
CheckText "docs\roadmap\v012-p2-s2-first-master-screen-target.md" "v012-p2-s2 - Choose first /master screen target"
CheckText "docs\roadmap\v012-p2-s2-first-master-screen-target.md" "Master System Home"
CheckText "docs\roadmap\v012-p2-s2-first-master-screen-target.md" "/master"
CheckText "docs\roadmap\v012-p2-s2-first-master-screen-target.md" "apps/master-system/web/routes/master/index.html"
CheckText "docs\roadmap\v012-p2-s2-first-master-screen-target.md" "top-level /master entry point"
CheckText "docs\roadmap\v012-p2-s2-first-master-screen-target.md" "v012-p2-s3 - Add static screen scaffold"
CheckText "docs\roadmap\v012-p2-s2-first-master-screen-target.md" "This slice chooses the target only"
CheckText "docs\roadmap\v012-p2-s2-first-master-screen-target.md" "No visible code is added in this slice"
CheckText "docs\roadmap\v012-p2-s2-first-master-screen-target.md" "No visible-code implementation is started in this slice"
CheckText "docs\roadmap\v012-p2-s2-first-master-screen-target.md" "No static screen scaffold is added in this slice"
CheckText "docs\roadmap\v012-p2-s2-first-master-screen-target.md" "No runtime server is built in this slice"
CheckText "docs\roadmap\v012-p2-s2-first-master-screen-target.md" "No API route is added in this slice"
CheckText "docs\roadmap\v012-p2-s2-first-master-screen-target.md" "No live data is connected in this slice"
CheckText "docs\roadmap\v012-p2-s2-first-master-screen-target.md" "No automation is enabled in this slice"
CheckText "docs\reviews\v012-p2-s2-first-master-screen-target-review.md" "First visible-code target chosen"
CheckText "docs\smoke\v012-p2-s2-first-master-screen-target-check.md" "First visible-code target chosen"
CheckText "apps\master-system\web\routes\master\index.html" "Master System Home"
CheckText "apps\master-system\web\routes\master\index.html" "MY EYES ONLY"
CheckText "apps\master-system\web\routes\master\index.html" "data-master-route"
CheckText "apps\master-system\web\routes\master\index.html" "data-slice"
CheckText "apps\master-system\web\routes\master\index.html" "Static / Read-only / No live data"
CheckText "apps\master-system\web\routes\master\index.html" "Master Console"
CheckText "apps\master-system\web\routes\master\index.html" "Dev Console"
CheckText "apps\master-system\web\routes\master\index.html" "AI / Lab Boundary"
CheckText "apps\master-system\web\routes\master\index.html" "Runtime server"
CheckText "apps\master-system\web\routes\master\index.html" "Not built"
CheckText "apps\master-system\web\routes\master\index.html" "API listener"
CheckText "apps\master-system\web\routes\master\index.html" "Live data connection"
CheckText "apps\master-system\web\routes\master\index.html" "Not connected"
CheckText "apps\master-system\web\routes\master\index.html" "Automation disabled. No live action is performed."
CheckText "docs\ui\v012-p2-s3-master-home-static-scaffold.md" "v012-p2-s3 - Add static screen scaffold"
CheckText "docs\ui\v012-p2-s3-master-home-static-scaffold.md" "No navigation entry is added in this slice"
CheckText "docs\ui\v012-p2-s3-master-home-static-scaffold.md" "No runtime server is built in this slice"
CheckText "docs\ui\v012-p2-s3-master-home-static-scaffold.md" "No API route is added in this slice"
CheckText "docs\reviews\v012-p2-s3-static-screen-scaffold-review.md" "First visible code added"
CheckText "docs\smoke\v012-p2-s3-static-screen-scaffold-check.md" "Static Master System Home scaffold added"
CheckText "apps\master-system\web\routes\master\index.html" "Static navigation preview"
CheckText "apps\master-system\web\routes\master\index.html" "data-nav-mode"
CheckText "apps\master-system\web\routes\master\index.html" "static-no-live-action"
CheckText "apps\master-system\web\routes\master\index.html" "Master Home"
CheckText "apps\master-system\web\routes\master\index.html" "Master Console"
CheckText "apps\master-system\web\routes\master\index.html" "Dev Console"
CheckText "apps\master-system\web\routes\master\index.html" "AI / Lab Boundary"
CheckText "apps\master-system\web\routes\master\index.html" "Preview-only destination"
CheckText "apps\master-system\web\routes\master\index.html" "No runtime control exists"
CheckText "apps\master-system\web\routes\master\index.html" "No model execution exists"
CheckText "docs\ui\v012-p2-s4-master-home-static-navigation.md" "v012-p2-s4 - Add navigation entry"
CheckText "docs\ui\v012-p2-s4-master-home-static-navigation.md" "No empty state is added in this slice"
CheckText "docs\ui\v012-p2-s4-master-home-static-navigation.md" "No JavaScript is added in this slice"
CheckText "docs\ui\v012-p2-s4-master-home-static-navigation.md" "No runtime server is built in this slice"
CheckText "docs\reviews\v012-p2-s4-static-navigation-entry-review.md" "Static navigation entry added"
CheckText "docs\smoke\v012-p2-s4-static-navigation-entry-check.md" "Static navigation entry added"
CheckText "apps\master-system\web\routes\master\index.html" "data-empty-state"
CheckText "apps\master-system\web\routes\master\index.html" "static-no-live-data"
CheckText "apps\master-system\web\routes\master\index.html" "Empty state · safe by default"
CheckText "apps\master-system\web\routes\master\index.html" "Nothing live is connected yet"
CheckText "apps\master-system\web\routes\master\index.html" "No live data loaded."
CheckText "apps\master-system\web\routes\master\index.html" "No actions available."
CheckText "apps\master-system\web\routes\master\index.html" "No automation running."
CheckText "apps\master-system\web\routes\master\index.html" "Future cards will start as fixture-backed and read-only."
CheckText "docs\ui\v012-p2-s5-master-home-static-empty-state.md" "v012-p2-s5 - Add empty state"
CheckText "docs\ui\v012-p2-s5-master-home-static-empty-state.md" "No fixture data is added in this slice"
CheckText "docs\ui\v012-p2-s5-master-home-static-empty-state.md" "No JavaScript is added in this slice"
CheckText "docs\ui\v012-p2-s5-master-home-static-empty-state.md" "No runtime server is built in this slice"
CheckText "docs\reviews\v012-p2-s5-static-empty-state-review.md" "Static empty state added"
CheckText "docs\smoke\v012-p2-s5-static-empty-state-check.md" "Static empty state added"
CheckText "apps\master-system\web\routes\master\index.html" "fixture-backed-read-only"
CheckText "apps\master-system\web\routes\master\index.html" "Read-only fixture cards:"
CheckText "apps\master-system\web\routes\master\index.html" "These values are local fixture data only."
CheckText "apps\master-system\web\routes\master\index.html" "not API-backed"
CheckText "apps\master-system\web\routes\master\index.html" "not database-backed"
CheckText "apps\master-system\web\routes\master\index.html" "not connected to automation"
CheckText "apps\master-system\web\routes\master\index.html" "Master Console"
CheckText "apps\master-system\web\routes\master\index.html" "Dev Console"
CheckText "apps\master-system\web\routes\master\index.html" "AI / Lab Boundary"
CheckText "apps\master-system\web\routes\master\index.html" "Edge Watchdog"
CheckText "apps\master-system\web\fixtures\v012-p2-s6-master-home-cards.json" "fixture-backed-read-only-no-live-data"
CheckText "apps\master-system\web\fixtures\v012-p2-s6-master-home-cards.json" "read-only fixture"
CheckText "apps\master-system\web\fixtures\v012-p2-s6-master-home-cards.json" "Local fixture only. Not live data."
CheckText "docs\ui\v012-p2-s6-master-home-fixture-backed-read-only-cards.md" "v012-p2-s6 - Add fixture-backed read-only cards"
CheckText "docs\ui\v012-p2-s6-master-home-fixture-backed-read-only-cards.md" "No disabled control panel is added in this slice"
CheckText "docs\ui\v012-p2-s6-master-home-fixture-backed-read-only-cards.md" "No JavaScript is added in this slice"
CheckText "docs\ui\v012-p2-s6-master-home-fixture-backed-read-only-cards.md" "No runtime server is built in this slice"
CheckText "docs\reviews\v012-p2-s6-fixture-backed-read-only-cards-review.md" "Fixture-backed read-only cards added"
CheckText "docs\smoke\v012-p2-s6-fixture-backed-read-only-cards-check.md" "Fixture-backed read-only cards added"
CheckText "apps\master-system\web\routes\master\index.html" "Disabled control preview"
CheckText "apps\master-system\web\routes\master\index.html" "data-control-mode"
CheckText "apps\master-system\web\routes\master\index.html" "disabled-review-only"
CheckText "apps\master-system\web\routes\master\index.html" "data-control-state"
CheckText "apps\master-system\web\routes\master\index.html" "Restart Service"
CheckText "apps\master-system\web\routes\master\index.html" "Run Smoke Check"
CheckText "apps\master-system\web\routes\master\index.html" "Open AI Review"
CheckText "apps\master-system\web\routes\master\index.html" "Deploy Changes"
CheckText "apps\master-system\web\routes\master\index.html" "Control lock: visual only, read-only, no API writes, no automation, no command runner, no deployment."
CheckText "apps\master-system\web\routes\master\index.html" "No service restart action is built."
CheckText "apps\master-system\web\routes\master\index.html" "No command execution is connected."
CheckText "apps\master-system\web\routes\master\index.html" "No AI execution is connected."
CheckText "apps\master-system\web\routes\master\index.html" "No deployment action is built."
CheckText "docs\ui\v012-p2-s7-master-home-disabled-controls.md" "v012-p2-s7 - Add disabled controls"
CheckText "docs\ui\v012-p2-s7-master-home-disabled-controls.md" "No enabled controls are added in this slice"
CheckText "docs\ui\v012-p2-s7-master-home-disabled-controls.md" "No JavaScript is added in this slice"
CheckText "docs\ui\v012-p2-s7-master-home-disabled-controls.md" "No runtime server is built in this slice"
CheckText "docs\ui\v012-p2-s7-master-home-disabled-controls.md" "No API write is added in this slice"
CheckText "docs\reviews\v012-p2-s7-disabled-controls-review.md" "Disabled controls added"
CheckText "docs\smoke\v012-p2-s7-disabled-controls-check.md" "Disabled controls added"
CheckText "apps\master-system\web\routes\master\index.html" "Offline / error copy preview"
CheckText "apps\master-system\web\routes\master\index.html" "data-error-offline-copy"
CheckText "apps\master-system\web\routes\master\index.html" "static-review-only"
CheckText "apps\master-system\web\routes\master\index.html" "Offline Mode"
CheckText "apps\master-system\web\routes\master\index.html" "Data Unavailable"
CheckText "apps\master-system\web\routes\master\index.html" "Action Blocked"
CheckText "apps\master-system\web\routes\master\index.html" "fail closed"
CheckText "apps\master-system\web\routes\master\index.html" "No live data is connected."
CheckText "apps\master-system\web\routes\master\index.html" "Controls remain disabled."
CheckText "apps\master-system\web\routes\master\index.html" "No command, restart, AI, automation, or deployment action is available."
CheckText "docs\ui\v012-p2-s8-master-home-error-offline-copy.md" "v012-p2-s8 - Add error/offline copy"
CheckText "docs\ui\v012-p2-s8-master-home-error-offline-copy.md" "No visual inspection checklist is added in this slice"
CheckText "docs\ui\v012-p2-s8-master-home-error-offline-copy.md" "No JavaScript is added in this slice"
CheckText "docs\ui\v012-p2-s8-master-home-error-offline-copy.md" "No runtime server is built in this slice"
CheckText "docs\ui\v012-p2-s8-master-home-error-offline-copy.md" "No API write is added in this slice"
CheckText "docs\reviews\v012-p2-s8-error-offline-copy-review.md" "Static error/offline copy added"
CheckText "docs\smoke\v012-p2-s8-error-offline-copy-check.md" "Static error/offline copy added"
CheckText "apps\master-system\web\routes\master\index.html" "Owner visual inspection checklist"
CheckText "apps\master-system\web\routes\master\index.html" "data-visual-inspection"
CheckText "apps\master-system\web\routes\master\index.html" "static-file-preview"
CheckText "apps\master-system\web\routes\master\index.html" "Open the static file directly"
CheckText "apps\master-system\web\routes\master\index.html" "localhost routing"
CheckText "apps\master-system\web\routes\master\index.html" "Owner-only framing"
CheckText "apps\master-system\web\routes\master\index.html" "No live behavior"
CheckText "apps\master-system\web\routes\master\index.html" "no login, no API call, no command runner, no automation, and no deployment exists"
CheckText "apps\master-system\web\routes\master\index.html" "future server route should use the canonical /master route first"
CheckText "apps\master-system\web\routes\master\index.html" "/master-home"
CheckText "apps\master-system\web\routes\master\index.html" "/master-console"
CheckText "docs\ui\v012-p2-s9-master-home-visual-inspection-checklist.md" "v012-p2-s9 - Add visual inspection checklist"
CheckText "docs\ui\v012-p2-s9-master-home-visual-inspection-checklist.md" "No localhost route is built in this slice"
CheckText "docs\ui\v012-p2-s9-master-home-visual-inspection-checklist.md" "No runtime server is built in this slice"
CheckText "docs\routes\v012-p2-s9-localhost-route-timing-note.md" "http://localhost:8000/master"
CheckText "docs\routes\v012-p2-s9-localhost-route-timing-note.md" "v012 / v0.1.2 = static visual foundation"
CheckText "docs\routes\v012-p2-s9-localhost-route-timing-note.md" "v020 / v0.2.x or next approved server-boundary track"
CheckText "docs\reviews\v012-p2-s9-visual-inspection-checklist-review.md" "Static visual inspection checklist added"
CheckText "docs\smoke\v012-p2-s9-visual-inspection-checklist-check.md" "Static visual inspection checklist added"
CheckText "docs\fixes\v012-p2-s9-fix1-roadmap-localhost-route-alignment.md" "v020-p0 - Localhost Route / Server Boundary Planning"
CheckText "docs\fixes\v012-p2-s9-fix1-roadmap-localhost-route-alignment.md" "http://localhost:8000/master"
CheckText "docs\roadmap\v012-p2-s9-fix1-future-localhost-route-roadmap.md" "v020-p0 - Localhost Route / Server Boundary Planning"
CheckText "docs\roadmap\v012-p2-s9-fix1-future-localhost-route-roadmap.md" "/master-home"
CheckText "docs\roadmap\v012-p2-s9-fix1-future-localhost-route-roadmap.md" "/master-console"
CheckText "full-roadmap.md" "Roadmap Alignment - Future Localhost Route / Server Boundary"
CheckText "full-roadmap.md" "v020-p0 - Localhost Route / Server Boundary Planning"
CheckText "full-roadmap.md" "http://localhost:8000/master"
CheckText "docs\reviews\v012-p2-s9-fix1-roadmap-alignment-review.md" "Roadmap alignment fixed"
CheckText "docs\smoke\v012-p2-s9-fix1-roadmap-alignment-check.md" "Roadmap now records future localhost route/server-boundary work"
CheckText "docs\fixes\v012-p2-s9-fix2-checker-alignment.md" "last_approved_slice: v012-p2-s9"
CheckText "docs\fixes\v012-p2-s9-fix2-checker-alignment.md" "current_status: ready_for_thor_review"
CheckText "docs\smoke\v012-p2-s9-fix2-checker-alignment-check.md" "Checker expectations aligned"
CheckText "full-roadmap.md" "Approved Expansion Model"
CheckText "full-roadmap.md" "Original roadmap = strategic order"
CheckText "full-roadmap.md" "Expanded phases and slices = tactical build depth"
CheckText "full-roadmap.md" "v012-p2 - First Visible Static /master Build"
CheckText "full-roadmap.md" "v020-p0 - Localhost Route / Server Boundary Planning"
CheckText "full-roadmap.md" "http://localhost:8000/master"
CheckText "README.md" "# Master System"
CheckText "README.md" "What This Is"
CheckText "README.md" "Static Preview"
CheckText "README.md" "What Exists Now"
CheckText "README.md" "What Does Not Exist Yet"
CheckText "README.md" "Roadmap Summary"
CheckText "README.md" "Repository Layout"
CheckText "README.md" "Development Rules"
CheckText "README.md" "How To Verify"
CheckText "README.md" "Source Of Truth"
CheckText "docs\fixes\v012-p2-s9-fix3-readme-purpose-correction.md" "README.md had drifted into slice/update notes"
CheckText "docs\roadmap\v012-p2-s9-fix3-approved-expansion-roadmap.md" "v020-p0 - Localhost Route / Server Boundary Planning"
CheckText "docs\reviews\v012-p2-s9-fix3-review.md" "Roadmap expansion made explicit"
CheckText "docs\smoke\v012-p2-s9-fix3-smoke-check.md" "readme_project_purpose_restored: true"
CheckJsonText "full-roadmap.json" '"approved_expanded_build_depth_roadmap_visible_in_full_roadmap_json": true'
CheckJsonText "full-roadmap.json" '"approved_expanded_build_depth_roadmap_visible_in_full_roadmap_md": true'
CheckJsonText "full-roadmap.json" '"readme_project_purpose_restored": true'
CheckJsonText "full-roadmap.json" '"readme_no_longer_slice_log_first": true'
CheckJsonText "full-roadmap.json" '"approved_expanded_build_depth_roadmap"'
CheckJsonText "full-roadmap.json" '"v020-p0"'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s9_fix3_manifest": "Manifest json/v012-p2-s9-fix3-manifest.json"' 
CheckJsonText "full-roadmap.json" '"checker_alignment_fixed_v012_p2_s9_fix2": true'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"current_status": "ready_for_thor_review"'
CheckJsonText "full-roadmap.json" '"localhost_route_plan_added_to_roadmap": true'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s9_fix2_manifest": "Manifest json/v012-p2-s9-fix2-manifest.json"' 
CheckText "apps\master-system\web\routes\master\index.html" "Smoke check panel"
CheckText "apps\master-system\web\routes\master\index.html" "data-smoke-checks"
CheckText "apps\master-system\web\routes\master\index.html" "static-smoke-checks-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v012_p2_s10_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_smoke_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "RESULT: PASS"
CheckText "apps\master-system\web\routes\master\index.html" "No runtime server is started."
CheckText "apps\master-system\web\routes\master\index.html" "No API listener is started."
CheckText "apps\master-system\web\routes\master\index.html" "No command runner is connected."
CheckText "apps\master-system\web\routes\master\index.html" "No automation is enabled."
CheckText "apps\master-system\web\routes\master\index.html" "Passing smoke checks does not approve work."
CheckText "docs\ui\v012-p2-s10-master-home-smoke-checks.md" "v012-p2-s10 - Add smoke checks"
CheckText "docs\ui\v012-p2-s10-master-home-smoke-checks.md" "static repository check only"
CheckText "docs\ui\v012-p2-s10-master-home-smoke-checks.md" "No runtime server is built in this slice"
CheckText "docs\reviews\v012-p2-s10-smoke-checks-review.md" "Static smoke checks added"
CheckText "docs\smoke\v012-p2-s10-master-home-static-smoke-checks.md" "Static smoke checks added"
CheckText "docs\progress\v012-p2-s10-evidence.md" "Static smoke checks added for the Master System Home page"
CheckText "docs\acceptance-tests\v012-p2-s10.md" "Slice: v012-p2-s10 - Add smoke checks"
CheckText "docs\dev-prompts\v012-p2-s10.md" "Add smoke checks for the static Master System Home page"
CheckPath "docs\ui\v012-p2-s10-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v012_p2_s10_check.cmd"
CheckPath "scripts\master_system_v012_p2_s10_check.ps1"
CheckPath "Manifest json\v012-p2-s10-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"current_status": "ready_for_thor_review"'
CheckJsonText "full-roadmap.json" '"static_master_home_smoke_checks_added_v012_p2_s10": true'
CheckJsonText "full-roadmap.json" '"smoke_checks_added_for_p2_static_page": true'
CheckJsonText "full-roadmap.json" '"smoke_check_mode": "static-repository-check-only-no-runtime"'
CheckJsonText "full-roadmap.json" '"v012_p2_s10_manifest": "Manifest json/v012-p2-s10-manifest.json"'

CheckText "apps\master-system\web\routes\master\index.html" "Rollback notes panel"
CheckText "apps\master-system\web\routes\master\index.html" "data-rollback-notes"
CheckText "apps\master-system\web\routes\master\index.html" "static-rollback-notes-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "Restore the previous static file snapshot"
CheckText "apps\master-system\web\routes\master\index.html" "docs/ui/v012-p2-s11-master-home-previous-index-snapshot.html.txt"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v012_p2_s11_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v012_p2_s10_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "No rollback script is executed."
CheckText "apps\master-system\web\routes\master\index.html" "No automatic rollback is built."
CheckText "apps\master-system\web\routes\master\index.html" "No file overwrite is performed from the UI."
CheckText "docs\ui\v012-p2-s11-master-home-rollback-notes.md" "v012-p2-s11 - Add rollback notes"
CheckText "docs\rollback\v012-p2-s11-master-home-rollback-notes.md" "No rollback script is executed."
CheckText "docs\rollback\v012-p2-s11-master-home-rollback-notes.md" "No automatic rollback is built."
CheckText "docs\rollback\v012-p2-s11-master-home-rollback-notes.md" "No file overwrite is performed from the UI."
CheckText "docs\smoke\v012-p2-s11-master-home-rollback-notes-check.md" "Static rollback notes added"
CheckPath "scripts\master_system_v012_p2_s11_check.cmd"
CheckPath "scripts\master_system_v012_p2_s11_check.ps1"
CheckPath "docs\ui\v012-p2-s11-master-home-previous-index-snapshot.html.txt"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"static_master_home_rollback_notes_added_v012_p2_s11": true'
CheckJsonText "full-roadmap.json" '"rollback_notes_added_for_p2_static_page": true'
CheckJsonText "full-roadmap.json" '"rollback_note_mode": "static-repository-note-only-no-runtime"'
CheckJsonText "full-roadmap.json" '"v012_p2_s11_manifest": "Manifest json/v012-p2-s11-manifest.json"'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "Owner visual review gate"
CheckText "apps\master-system\web\routes\master\index.html" "data-owner-visual-review-gate"
CheckText "apps\master-system\web\routes\master\index.html" "owner-approval-required-static-review-only"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v012-p2-s12"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v012_p2_s12_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Passing checks alone does not approve this gate."
CheckText "apps\master-system\web\routes\master\index.html" "AI must not approve this gate."
CheckText "apps\master-system\web\routes\master\index.html" "Checker scripts must not approve this gate."
CheckText "docs\ui\v012-p2-s12-master-home-owner-visual-review-gate.md" "v012-p2-s12 - Owner visual review gate"
CheckText "docs\governance\v012-p2-s12-owner-visual-review-gate.md" "APPROVED: v012-p2-s12"
CheckText "docs\governance\v012-p2-s12-owner-visual-review-gate.md" "Passing checks alone does not approve this gate."
CheckText "docs\governance\v012-p2-s12-owner-visual-review-gate.md" "AI must not approve this gate."
CheckText "docs\governance\v012-p2-s12-owner-visual-review-gate.md" "Checker scripts must not approve this gate."
CheckText "docs\smoke\v012-p2-s12-owner-visual-review-gate-check.md" "Owner visual review gate added"
CheckText "docs\reviews\v012-p2-s12-owner-visual-review-gate-review.md" "Owner visual review gate added"
CheckText "docs\progress\v012-p2-s12-evidence.md" "Owner visual review gate added for the Master System Home page"
CheckText "docs\acceptance-tests\v012-p2-s12.md" "Slice: v012-p2-s12 - Owner visual review gate"
CheckText "docs\dev-prompts\v012-p2-s12.md" "Add the owner visual review gate for the static Master System Home page"
CheckPath "scripts\master_system_v012_p2_s12_check.cmd"
CheckPath "scripts\master_system_v012_p2_s12_check.ps1"
CheckPath "docs\ui\v012-p2-s12-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json\v012-p2-s12-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"static_master_home_owner_visual_review_gate_added_v012_p2_s12": true'
CheckJsonText "full-roadmap.json" '"owner_visual_review_gate_added_for_p2_static_page": true'
CheckJsonText "full-roadmap.json" '"owner_visual_review_gate_mode": "owner-approval-gate-static-review-only-no-runtime"'
CheckJsonText "full-roadmap.json" '"v012_p2_s12_manifest": "Manifest json/v012-p2-s12-manifest.json"'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "Polish pass"
CheckText "apps\master-system\web\routes\master\index.html" "data-polish-pass"
CheckText "apps\master-system\web\routes\master\index.html" "static-polish-pass-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v012-p2-s13"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v012_p2_s13_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "No JavaScript is added."
CheckText "apps\master-system\web\routes\master\index.html" "No enabled controls are added."
CheckText "apps\master-system\web\routes\master\index.html" "No runtime behavior changes are made."
CheckText "docs\ui\v012-p2-s13-master-home-polish-pass.md" "v012-p2-s13 - Polish pass"
CheckText "docs\polish\v012-p2-s13-static-polish-pass.md" "Static Polish Pass"
CheckText "docs\polish\v012-p2-s13-static-polish-pass.md" "No JavaScript is added."
CheckText "docs\smoke\v012-p2-s13-polish-pass-check.md" "Static polish pass added"
CheckText "docs\reviews\v012-p2-s13-polish-pass-review.md" "Static polish pass added"
CheckText "docs\progress\v012-p2-s13-evidence.md" "Static polish pass added for the Master System Home page"
CheckText "docs\acceptance-tests\v012-p2-s13.md" "Slice: v012-p2-s13 - Polish pass"
CheckText "docs\dev-prompts\v012-p2-s13.md" "Add the polish pass for the static Master System Home page"
CheckPath "scripts\master_system_v012_p2_s13_check.cmd"
CheckPath "scripts\master_system_v012_p2_s13_check.ps1"
CheckPath "docs\ui\v012-p2-s13-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json\v012-p2-s13-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"static_master_home_polish_pass_added_v012_p2_s13": true'
CheckJsonText "full-roadmap.json" '"polish_pass_added_for_p2_static_page": true'
CheckJsonText "full-roadmap.json" '"polish_pass_mode": "static-polish-pass-only-no-runtime"'
CheckJsonText "full-roadmap.json" '"v012_p2_s13_manifest": "Manifest json/v012-p2-s13-manifest.json"'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "Phase approval lock"
CheckText "apps\master-system\web\routes\master\index.html" "data-phase-approval-lock"
CheckText "apps\master-system\web\routes\master\index.html" "static-phase-lock-owner-gated-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v012-p2-s14"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v012_p2_s14_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "The next version does not begin automatically."
CheckText "docs\ui\v012-p2-s14-master-home-phase-approval-lock.md" "v012-p2-s14 - Phase approval lock"
CheckText "docs\governance\v012-p2-phase-2-approval-lock.md" "v012-p2-s14 - Phase approval lock"
CheckText "docs\governance\v012-p2-phase-2-approval-lock.md" "v012-p2 is locked complete through v012-p2-s13"
CheckText "docs\governance\v012-p2-phase-2-approval-lock.md" "v013 / v0.1.3 - Dev Dashboard roadmap visibility scaffold"
CheckText "docs\governance\v012-p2-phase-2-approval-lock.md" "v013-p0-s1 - Confirm finish static foundation, evidence, smoke checks, rollback notes, and v0.1 lock"
CheckText "docs\governance\v012-p2-phase-2-approval-lock.md" "The next version does not begin automatically."
CheckText "docs\governance\v012-p2-phase-2-approval-lock.md" "No localhost route is built in this slice."
CheckText "docs\smoke\v012-p2-s14-phase-approval-lock-check.md" "Phase 2 approval lock recorded"
CheckText "docs\reviews\v012-p2-s14-phase-approval-lock-review.md" "Phase 2 approval lock recorded"
CheckText "docs\progress\v012-p2-s14-evidence.md" "Phase 2 approval lock recorded for the Master System Home page"
CheckText "docs\acceptance-tests\v012-p2-s14.md" "Slice: v012-p2-s14 - Phase approval lock"
CheckText "docs\dev-prompts\v012-p2-s14.md" "Add the Phase approval lock for the static Master System Home page"
CheckPath "scripts\master_system_v012_p2_s14_check.cmd"
CheckPath "scripts\master_system_v012_p2_s14_check.ps1"
CheckPath "docs\ui\v012-p2-s14-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json\v012-p2-s14-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"v012_p2_phase_2_approval_lock": true'
CheckJsonText "full-roadmap.json" '"v012_p2_complete_through": "v012-p2-s14"'
CheckJsonText "full-roadmap.json" '"v013_prepared_locked": true'
CheckJsonText "full-roadmap.json" '"phase_2_lock_mode": "static-phase-lock-owner-gated-no-runtime"'
CheckJsonText "full-roadmap.json" '"v012_p2_s14_manifest": "Manifest json/v012-p2-s14-manifest.json"'
CheckJsonText "full-roadmap.json" '"next_version_started": true'
CheckJsonText "full-roadmap.json" '"next_phase_started": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "v013 foundation confirmation"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-foundation-confirmation"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-transition-confirmation-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p0-s1"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p0_s1_check.cmd"
CheckText "docs\ui\v013-p0-s1-master-home-foundation-confirmation.md" "v013-p0-s1 - Static Foundation Confirmation Panel"
CheckText "docs\governance\v013-p0-s1-static-foundation-confirmation.md" "v013-p0-s1 Static Foundation Confirmation"
CheckText "docs\governance\v013-p0-s1-static-foundation-confirmation.md" "v013 is now active only because Thor explicitly proceeded after approving v012-p2-s14."
CheckText "docs\governance\v013-p0-s1-static-foundation-confirmation.md" "This slice does not build the Dev Dashboard yet."
CheckText "docs\reviews\v013-p0-s1-static-foundation-confirmation-review.md" "v012-p2-s14 is recorded as owner-approved."
CheckText "docs\smoke\v013-p0-s1-confirmation-check.md" "v013-p0-s1 confirms the static foundation chain."
CheckText "docs\progress\v013-p0-s1-evidence.md" "Static foundation: confirmed."
CheckText "docs\acceptance-tests\v013-p0-s1.md" "Slice: v013-p0-s1 - Confirm finish static foundation, evidence, smoke checks, rollback notes, and v0.1 lock"
CheckText "docs\dev-prompts\v013-p0-s1.md" "Confirm the static foundation, evidence, smoke checks, rollback notes, and v0.1 lock before starting any Dev Dashboard roadmap visibility scaffold work."
CheckPath "docs\ui\v013-p0-s1-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p0_s1_check.cmd"
CheckPath "scripts\master_system_v013_p0_s1_check.ps1"
CheckPath "Manifest json\v013-p0-s1-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v012_p2_phase_2_approval_lock": true'
CheckJsonText "full-roadmap.json" '"v012_p2_complete_through": "v012-p2-s14"'
CheckJsonText "full-roadmap.json" '"v013_started_by_owner_after_v012_lock": true'
CheckJsonText "full-roadmap.json" '"v013_planning_track_active": true'
CheckJsonText "full-roadmap.json" '"v013_p0_s1_static_foundation_confirmation_added": true'
CheckJsonText "full-roadmap.json" '"v013_p0_s1_foundation_confirmation_mode": "static-v013-transition-confirmation-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p0_s1_manifest": "Manifest json/v013-p0-s1-manifest.json"'
CheckJsonText "full-roadmap.json" '"static_foundation_confirmed": true'
CheckJsonText "full-roadmap.json" '"evidence_confirmed": true'
CheckJsonText "full-roadmap.json" '"smoke_checks_confirmed": true'
CheckJsonText "full-roadmap.json" '"rollback_notes_confirmed": true'
CheckJsonText "full-roadmap.json" '"v01_lock_chain_confirmed": true'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "v013 safety boundary definition"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-safety-boundary"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-safety-boundary-definition-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p0-s2"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p0_s2_check.cmd"
CheckText "docs\ui\v013-p0-s2-master-home-safety-boundary.md" "v013-p0-s2 - Safety Boundary Panel"
CheckText "docs\governance\v013-p0-s2-safety-boundary.md" "v013-p0-s2 Safety Boundary"
CheckText "docs\governance\v013-p0-s2-safety-boundary.md" "Allowed work must remain review-only and direct-file safe."
CheckText "docs\governance\v013-p0-s2-safety-boundary.md" "No runtime server is built in this slice."
CheckText "docs\reviews\v013-p0-s2-safety-boundary-review.md" "v013-p0-s1 is recorded as owner-approved."
CheckText "docs\smoke\v013-p0-s2-safety-boundary-check.md" "v013-p0-s2 defines the safety boundary"
CheckText "docs\progress\v013-p0-s2-evidence.md" "Static text: allowed."
CheckText "docs\progress\v013-p0-s2-evidence.md" "Dev Dashboard runtime: not built."
CheckText "docs\acceptance-tests\v013-p0-s2.md" "Slice: v013-p0-s2 - Define safety boundary"
CheckText "docs\dev-prompts\v013-p0-s2.md" "Define the v013 safety boundary before any Dev Dashboard roadmap visibility scaffold build increment proceeds."
CheckPath "docs\ui\v013-p0-s2-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p0_s2_check.cmd"
CheckPath "scripts\master_system_v013_p0_s2_check.ps1"
CheckPath "Manifest json\v013-p0-s2-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p0_s1_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p0_complete_through": "v013-p0-s12"'
CheckJsonText "full-roadmap.json" '"v013_p0_s2_safety_boundary_defined": true'
CheckJsonText "full-roadmap.json" '"v013_p0_s2_safety_boundary_mode": "static-v013-safety-boundary-definition-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p0_s2_manifest": "Manifest json/v013-p0-s2-manifest.json"'
CheckJsonText "full-roadmap.json" '"allowed_work"'
CheckJsonText "full-roadmap.json" '"locked_work"'
CheckJsonText "full-roadmap.json" '"static text"'
CheckJsonText "full-roadmap.json" '"Dev Dashboard runtime"'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "v013 not-allowed work definition"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-not-allowed-work"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-not-allowed-work-definition-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p0-s3"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p0_s3_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime or runtime dashboard behavior."
CheckText "docs\ui\v013-p0-s3-master-home-not-allowed-work.md" "v013-p0-s3 - Not-Allowed Work Panel"
CheckText "docs\governance\v013-p0-s3-not-allowed-work.md" "v013-p0-s3 Not-Allowed Work Boundary"
CheckText "docs\governance\v013-p0-s3-not-allowed-work.md" "No API route is added in this slice."
CheckText "docs\reviews\v013-p0-s3-not-allowed-work-review.md" "v013-p0-s2 is recorded as owner-approved."
CheckText "docs\smoke\v013-p0-s3-not-allowed-work-check.md" "v013-p0-s3 defines the not-allowed work boundary"
CheckText "docs\progress\v013-p0-s3-evidence.md" "Runtime dashboard behavior: not built."
CheckText "docs\progress\v013-p0-s3-evidence.md" "Static text: allowed."
CheckText "docs\acceptance-tests\v013-p0-s3.md" "Slice: v013-p0-s3 - Define not-allowed work"
CheckText "docs\dev-prompts\v013-p0-s3.md" "Define not-allowed work before any Dev Dashboard roadmap visibility scaffold file/route/doc mapping proceeds."
CheckPath "docs\ui\v013-p0-s3-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p0_s3_check.cmd"
CheckPath "scripts\master_system_v013_p0_s3_check.ps1"
CheckPath "Manifest json\v013-p0-s3-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p0_s2_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p0_complete_through": "v013-p0-s12"'
CheckJsonText "full-roadmap.json" '"v013_p0_s3_not_allowed_work_defined": true'
CheckJsonText "full-roadmap.json" '"v013_p0_s3_not_allowed_work_mode": "static-v013-not-allowed-work-definition-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p0_s3_manifest": "Manifest json/v013-p0-s3-manifest.json"'
CheckJsonText "full-roadmap.json" '"not_allowed_work"'
CheckJsonText "full-roadmap.json" '"runtime dashboard behavior"'
CheckJsonText "full-roadmap.json" '"Dev Dashboard runtime"'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "v013 affected files/routes/docs map"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-affected-map"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-affected-files-routes-docs-map-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p0-s4"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p0_s4_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "apps\master-system\web\routes\master\index.html"
CheckText "apps\master-system\web\routes\master\index.html" "No localhost route is created."
CheckText "docs\ui\v013-p0-s4-master-home-affected-map.md" "v013-p0-s4 - Affected Files Routes Docs Map"
CheckText "docs\governance\v013-p0-s4-affected-files-routes-docs.md" "v013-p0-s4 Affected Files Routes Docs Map"
CheckText "docs\governance\v013-p0-s4-affected-files-routes-docs.md" "No scaffold build begins in this slice."
CheckText "docs\reviews\v013-p0-s4-affected-map-review.md" "v013-p0-s3 is recorded as owner-approved."
CheckText "docs\smoke\v013-p0-s4-affected-map-check.md" "v013-p0-s4 maps affected files, routes, and docs"
CheckText "docs\progress\v013-p0-s4-evidence.md" 'Affected static file: `apps/master-system/web/routes/master/index.html`.'
CheckText "docs\progress\v013-p0-s4-evidence.md" "Scaffold build: not started."
CheckText "docs\fixes\v013-p0-s4-fix1-checker-alignment.md" "v013-p0-s4-fix1 - Checker alignment"
CheckText "docs\fixes\v013-p0-s4-fix1-checker-alignment.md" "CheckNotPath helper added"
CheckText "docs\fixes\v013-p0-s4-fix1-checker-alignment.md" "PowerShell backtick literal fixed"
CheckText "docs\smoke\v013-p0-s4-fix1-checker-alignment-check.md" "v013-p0-s4 checker alignment fixed"
CheckPath "Manifest json\v013-p0-s4-fix1-manifest.json"
CheckJsonText "full-roadmap.json" '"v013_p0_s4_fix1_checker_alignment_fixed": true'
CheckJsonText "full-roadmap.json" '"v013_p0_s4_fix1_manifest": "Manifest json/v013-p0-s4-fix1-manifest.json"'

CheckText "docs\acceptance-tests\v013-p0-s4.md" "Slice: v013-p0-s4 - Map affected files/routes/docs"
CheckText "docs\dev-prompts\v013-p0-s4.md" "Map affected files/routes/docs before any Dev Dashboard roadmap visibility scaffold build increment proceeds."
CheckPath "docs\ui\v013-p0-s4-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p0_s4_check.cmd"
CheckPath "scripts\master_system_v013_p0_s4_check.ps1"
CheckPath "Manifest json\v013-p0-s4-manifest.json"
CheckNotPath "v013-p0-s4-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p0_s3_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p0_complete_through": "v013-p0-s12"'
CheckJsonText "full-roadmap.json" '"v013_p0_s4_affected_files_routes_docs_mapped": true'
CheckJsonText "full-roadmap.json" '"v013_p0_s4_affected_map_mode": "static-v013-affected-files-routes-docs-map-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p0_s4_manifest": "Manifest json/v013-p0-s4-manifest.json"'
CheckJsonText "full-roadmap.json" '"affected_files"'
CheckJsonText "full-roadmap.json" '"affected_routes"'
CheckJsonText "full-roadmap.json" '"affected_docs"'
CheckJsonText "full-roadmap.json" '"scaffold_build_started": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "v013 planned scaffold increment"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-scaffold-increment"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-planned-scaffold-increment-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p0-s5"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p0_s5_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Roadmap status placeholder"
CheckText "apps\master-system\web\routes\master\index.html" "Evidence ledger placeholder"
CheckText "apps\master-system\web\routes\master\index.html" "Smoke check status placeholder"
CheckText "apps\master-system\web\routes\master\index.html" "Owner approval gate placeholder"
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\ui\v013-p0-s5-master-home-scaffold-increment.md" "v013-p0-s5 - Planned Scaffold Increment Panel"
CheckText "docs\governance\v013-p0-s5-planned-scaffold-increment.md" "v013-p0-s5 Planned Scaffold Increment Boundary"
CheckText "docs\governance\v013-p0-s5-planned-scaffold-increment.md" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\reviews\v013-p0-s5-scaffold-increment-review.md" "v013-p0-s4 is recorded as owner-approved after fix1."
CheckText "docs\smoke\v013-p0-s5-scaffold-increment-check.md" "v013-p0-s5 adds a static/read-only scaffold increment"
CheckText "docs\progress\v013-p0-s5-evidence.md" "Planned scaffold increment: added."
CheckText "docs\progress\v013-p0-s5-evidence.md" "Dev Dashboard runtime: not built."
CheckText "docs\acceptance-tests\v013-p0-s5.md" "Slice: v013-p0-s5 - Add scaffold or planned build increment"
CheckText "docs\dev-prompts\v013-p0-s5.md" "Add the static/read-only scaffold or planned build increment"
CheckPath "docs\ui\v013-p0-s5-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p0_s5_check.cmd"
CheckPath "scripts\master_system_v013_p0_s5_check.ps1"
CheckPath "Manifest json\v013-p0-s5-manifest.json"
CheckNotPath "v013-p0-s5-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p0_s4_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p0_complete_through": "v013-p0-s12"'
CheckJsonText "full-roadmap.json" '"v013_p0_s5_static_scaffold_increment_added": true'
CheckJsonText "full-roadmap.json" '"v013_p0_s5_scaffold_increment_mode": "static-v013-planned-scaffold-increment-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p0_s5_manifest": "Manifest json/v013-p0-s5-manifest.json"'
CheckJsonText "full-roadmap.json" '"static_scaffold_increment_added": true'
CheckJsonText "full-roadmap.json" '"planned_build_increment_added": true'
CheckJsonText "full-roadmap.json" '"Roadmap status placeholder"'
CheckJsonText "full-roadmap.json" '"Evidence ledger placeholder"'
CheckJsonText "full-roadmap.json" '"Smoke check status placeholder"'
CheckJsonText "full-roadmap.json" '"Owner approval gate placeholder"'
CheckJsonText "full-roadmap.json" '"scaffold_build_started": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "v013 visible/readable evidence"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-visible-evidence"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-visible-readable-evidence-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p0-s6"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p0_s6_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Visible evidence ledger"
CheckText "apps\master-system\web\routes\master\index.html" "Readable proof chain"
CheckText "apps\master-system\web\routes\master\index.html" "Smoke evidence link"
CheckText "apps\master-system\web\routes\master\index.html" "Owner gate evidence"
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\ui\v013-p0-s6-master-home-visible-readable-evidence.md" "v013-p0-s6 - Visible Readable Evidence Panel"
CheckText "docs\governance\v013-p0-s6-visible-readable-evidence.md" "v013-p0-s6 Visible Readable Evidence Boundary"
CheckText "docs\governance\v013-p0-s6-visible-readable-evidence.md" "No live evidence feed is added in this slice."
CheckText "docs\reviews\v013-p0-s6-visible-readable-evidence-review.md" "v013-p0-s5 is recorded as owner-approved."
CheckText "docs\smoke\v013-p0-s6-visible-readable-evidence-check.md" "v013-p0-s6 adds static visible/readable evidence"
CheckText "docs\progress\v013-p0-s6-evidence.md" "Visible evidence ledger: added."
CheckText "docs\progress\v013-p0-s6-evidence.md" "Live evidence feed: not built."
CheckText "docs\evidence\v013-p0-s6-visible-readable-evidence-ledger.md" "Visible Readable Evidence Ledger"
CheckText "docs\acceptance-tests\v013-p0-s6.md" "Slice: v013-p0-s6 - Add visible/readable evidence"
CheckText "docs\dev-prompts\v013-p0-s6.md" "Add static visible/readable evidence"
CheckPath "docs\ui\v013-p0-s6-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p0_s6_check.cmd"
CheckPath "scripts\master_system_v013_p0_s6_check.ps1"
CheckPath "Manifest json\v013-p0-s6-manifest.json"
CheckNotPath "v013-p0-s6-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p0_s5_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p0_complete_through": "v013-p0-s12"'
CheckJsonText "full-roadmap.json" '"v013_p0_s6_visible_readable_evidence_added": true'
CheckJsonText "full-roadmap.json" '"v013_p0_s6_visible_readable_evidence_mode": "static-v013-visible-readable-evidence-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p0_s6_manifest": "Manifest json/v013-p0-s6-manifest.json"'
CheckJsonText "full-roadmap.json" '"visible_readable_evidence_added": true'
CheckJsonText "full-roadmap.json" '"visible_evidence_ledger_added": true'
CheckJsonText "full-roadmap.json" '"readable_proof_chain_added": true'
CheckJsonText "full-roadmap.json" '"smoke_evidence_link_added": true'
CheckJsonText "full-roadmap.json" '"owner_gate_evidence_added": true'
CheckJsonText "full-roadmap.json" '"live_evidence_feed_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "v013 fallback/error copy"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-fallback-error-copy"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-fallback-error-copy-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p0-s7"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p0_s7_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Roadmap unavailable"
CheckText "apps\master-system\web\routes\master\index.html" "Evidence unavailable"
CheckText "apps\master-system\web\routes\master\index.html" "Smoke status unknown"
CheckText "apps\master-system\web\routes\master\index.html" "Action blocked"
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\ui\v013-p0-s7-master-home-fallback-error-copy.md" "v013-p0-s7 - Fallback Error Copy Panel"
CheckText "docs\governance\v013-p0-s7-fallback-error-copy.md" "v013-p0-s7 Fallback Error Copy Boundary"
CheckText "docs\governance\v013-p0-s7-fallback-error-copy.md" "No live retry is added in this slice."
CheckText "docs\reviews\v013-p0-s7-fallback-error-copy-review.md" "v013-p0-s6 is recorded as owner-approved."
CheckText "docs\smoke\v013-p0-s7-fallback-error-copy-check.md" "v013-p0-s7 adds static fallback/error copy"
CheckText "docs\progress\v013-p0-s7-evidence.md" "Roadmap unavailable copy: added."
CheckText "docs\progress\v013-p0-s7-evidence.md" "Live retry behavior: not built."
CheckText "docs\evidence\v013-p0-s7-fallback-error-copy-ledger.md" "Fallback Error Copy Ledger"
CheckText "docs\acceptance-tests\v013-p0-s7.md" "Slice: v013-p0-s7 - Add fallback/error copy"
CheckText "docs\dev-prompts\v013-p0-s7.md" "Add static fallback/error copy"
CheckPath "docs\ui\v013-p0-s7-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p0_s7_check.cmd"
CheckPath "scripts\master_system_v013_p0_s7_check.ps1"
CheckPath "Manifest json\v013-p0-s7-manifest.json"
CheckNotPath "v013-p0-s7-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p0_s6_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p0_complete_through": "v013-p0-s12"'
CheckJsonText "full-roadmap.json" '"v013_p0_s7_fallback_error_copy_added": true'
CheckJsonText "full-roadmap.json" '"v013_p0_s7_fallback_error_copy_mode": "static-v013-fallback-error-copy-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p0_s7_manifest": "Manifest json/v013-p0-s7-manifest.json"'
CheckJsonText "full-roadmap.json" '"fallback_error_copy_added": true'
CheckJsonText "full-roadmap.json" '"roadmap_unavailable_copy_added": true'
CheckJsonText "full-roadmap.json" '"evidence_unavailable_copy_added": true'
CheckJsonText "full-roadmap.json" '"smoke_status_unknown_copy_added": true'
CheckJsonText "full-roadmap.json" '"action_blocked_copy_added": true'
CheckJsonText "full-roadmap.json" '"live_retry_behavior_built": false'
CheckJsonText "full-roadmap.json" '"reload_behavior_built": false'
CheckJsonText "full-roadmap.json" '"polling_behavior_built": false'
CheckJsonText "full-roadmap.json" '"runtime_error_handler_built": false'
CheckJsonText "full-roadmap.json" '"live_evidence_feed_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "v013 smoke/acceptance checks"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-smoke-acceptance-checks"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-smoke-acceptance-checks-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p0-s8"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p0_s8_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Smoke check command"
CheckText "apps\master-system\web\routes\master\index.html" "Acceptance checklist"
CheckText "apps\master-system\web\routes\master\index.html" "RESULT: PASS"
CheckText "apps\master-system\web\routes\master\index.html" "Passing checks alone does not approve this slice"
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\ui\v013-p0-s8-master-home-smoke-acceptance-checks.md" "v013-p0-s8 - Smoke Acceptance Checks Panel"
CheckText "docs\governance\v013-p0-s8-smoke-acceptance-checks.md" "v013-p0-s8 Smoke Acceptance Checks Boundary"
CheckText "docs\governance\v013-p0-s8-smoke-acceptance-checks.md" "No check is run from the UI."
CheckText "docs\reviews\v013-p0-s8-smoke-acceptance-checks-review.md" "v013-p0-s7 is recorded as owner-approved."
CheckText "docs\smoke\v013-p0-s8-smoke-acceptance-checks.md" "v013-p0-s8 adds static smoke/acceptance check visibility"
CheckText "docs\progress\v013-p0-s8-evidence.md" "Smoke check command visible: added."
CheckText "docs\progress\v013-p0-s8-evidence.md" "UI-triggered check runner: not built."
CheckText "docs\evidence\v013-p0-s8-smoke-acceptance-ledger.md" "Smoke Acceptance Ledger"
CheckText "docs\acceptance-tests\v013-p0-s8.md" "Slice: v013-p0-s8 - Add smoke/acceptance checks"
CheckText "docs\dev-prompts\v013-p0-s8.md" "Add static smoke/acceptance checks"
CheckPath "docs\ui\v013-p0-s8-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p0_s8_check.cmd"
CheckPath "scripts\master_system_v013_p0_s8_check.ps1"
CheckPath "Manifest json\v013-p0-s8-manifest.json"
CheckNotPath "v013-p0-s8-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p0_s7_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p0_complete_through": "v013-p0-s12"'
CheckJsonText "full-roadmap.json" '"v013_p0_s8_smoke_acceptance_checks_added": true'
CheckJsonText "full-roadmap.json" '"v013_p0_s8_smoke_acceptance_checks_mode": "static-v013-smoke-acceptance-checks-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p0_s8_manifest": "Manifest json/v013-p0-s8-manifest.json"'
CheckJsonText "full-roadmap.json" '"smoke_acceptance_checks_added": true'
CheckJsonText "full-roadmap.json" '"smoke_check_command_visible": true'
CheckJsonText "full-roadmap.json" '"acceptance_checklist_visible": true'
CheckJsonText "full-roadmap.json" '"expected_result_copy_visible": true'
CheckJsonText "full-roadmap.json" '"owner_approval_rule_visible": true'
CheckJsonText "full-roadmap.json" '"ui_triggered_check_runner_built": false'
CheckJsonText "full-roadmap.json" '"acceptance_automation_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "v013 FAIL-results review"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-fail-results-review"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-fail-results-review-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p0-s9"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p0_s9_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "No blocking FAIL results are carried forward"
CheckText "apps\master-system\web\routes\master\index.html" "Previous checker fix carried forward: v013-p0-s4-fix1"
CheckText "apps\master-system\web\routes\master\index.html" "If Thor sees RESULT: FAIL"
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\ui\v013-p0-s9-master-home-fail-results-review.md" "v013-p0-s9 - FAIL Results Review Panel"
CheckText "docs\governance\v013-p0-s9-fail-results-review.md" "v013-p0-s9 FAIL Results Review Boundary"
CheckText "docs\governance\v013-p0-s9-fail-results-review.md" "No blocking FAIL results are carried forward."
CheckText "docs\governance\v013-p0-s9-fail-results-review.md" "Previous checker fix carried forward: v013-p0-s4-fix1."
CheckText "docs\reviews\v013-p0-s9-fail-results-review.md" "v013-p0-s8 is recorded as owner-approved."
CheckText "docs\smoke\v013-p0-s9-fail-results-review-check.md" "v013-p0-s9 adds static FAIL-results review visibility"
CheckText "docs\progress\v013-p0-s9-evidence.md" "FAIL-results review panel: added."
CheckText "docs\progress\v013-p0-s9-evidence.md" "Live FAIL scanner: not built."
CheckText "docs\evidence\v013-p0-s9-fail-results-ledger.md" "FAIL Results Ledger"
CheckText "docs\acceptance-tests\v013-p0-s9.md" "Slice: v013-p0-s9 - Fix any FAIL results"
CheckText "docs\dev-prompts\v013-p0-s9.md" "Add static FAIL-results review handling"
CheckPath "docs\ui\v013-p0-s9-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p0_s9_check.cmd"
CheckPath "scripts\master_system_v013_p0_s9_check.ps1"
CheckPath "Manifest json\v013-p0-s9-manifest.json"
CheckNotPath "v013-p0-s9-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p0_s8_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p0_complete_through": "v013-p0-s12"'
CheckJsonText "full-roadmap.json" '"v013_p0_s9_fail_results_review_added": true'
CheckJsonText "full-roadmap.json" '"v013_p0_s9_fail_results_review_mode": "static-v013-fail-results-review-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p0_s9_manifest": "Manifest json/v013-p0-s9-manifest.json"'
CheckJsonText "full-roadmap.json" '"fail_results_review_added": true'
CheckJsonText "full-roadmap.json" '"no_blocking_fail_results_carried_forward": true'
CheckJsonText "full-roadmap.json" '"previous_checker_fix_carried_forward_v013_p0_s4_fix1": true'
CheckJsonText "full-roadmap.json" '"stop_on_fail_rule_visible": true'
CheckJsonText "full-roadmap.json" '"live_fail_scanner_built": false'
CheckJsonText "full-roadmap.json" '"automatic_fix_runner_built": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_check_runner_built": false'
CheckJsonText "full-roadmap.json" '"acceptance_automation_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "v013 rollback/rescue notes"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-rollback-rescue-notes"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-rollback-rescue-notes-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p0-s10"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p0_s10_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Restore the previous static file snapshot only by manual owner action."
CheckText "apps\master-system\web\routes\master\index.html" "No rollback script is executed, no automatic rollback is built, and no UI file overwrite exists."
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\ui\v013-p0-s10-master-home-rollback-rescue-notes.md" "v013-p0-s10 - Rollback Rescue Notes Panel"
CheckText "docs\rollback\v013-p0-s10-rollback-rescue-notes.md" "v013-p0-s10 Rollback Rescue Notes"
CheckText "docs\rollback\v013-p0-s10-rollback-rescue-notes.md" "No rollback script is executed."
CheckText "docs\rollback\v013-p0-s10-rollback-rescue-notes.md" "No automatic rollback is built."
CheckText "docs\rollback\v013-p0-s10-rollback-rescue-notes.md" "No UI file overwrite is built."
CheckText "docs\reviews\v013-p0-s10-rollback-rescue-notes-review.md" "v013-p0-s9 is recorded as owner-approved."
CheckText "docs\smoke\v013-p0-s10-rollback-rescue-notes-check.md" "v013-p0-s10 adds static rollback/rescue notes visibility"
CheckText "docs\progress\v013-p0-s10-evidence.md" "Rollback/rescue notes panel: added."
CheckText "docs\progress\v013-p0-s10-evidence.md" "Rollback automation: not built."
CheckText "docs\evidence\v013-p0-s10-rollback-rescue-ledger.md" "Rollback Rescue Ledger"
CheckText "docs\acceptance-tests\v013-p0-s10.md" "Slice: v013-p0-s10 - Add rollback/rescue notes"
CheckText "docs\dev-prompts\v013-p0-s10.md" "Add static rollback/rescue notes"
CheckPath "docs\ui\v013-p0-s10-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p0_s10_check.cmd"
CheckPath "scripts\master_system_v013_p0_s10_check.ps1"
CheckPath "Manifest json\v013-p0-s10-manifest.json"
CheckNotPath "v013-p0-s10-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p0_s9_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p0_complete_through": "v013-p0-s12"'
CheckJsonText "full-roadmap.json" '"v013_p0_s10_rollback_rescue_notes_added": true'
CheckJsonText "full-roadmap.json" '"v013_p0_s10_rollback_rescue_notes_mode": "static-v013-rollback-rescue-notes-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p0_s10_manifest": "Manifest json/v013-p0-s10-manifest.json"'
CheckJsonText "full-roadmap.json" '"rollback_rescue_notes_added": true'
CheckJsonText "full-roadmap.json" '"previous_static_index_snapshot_recorded": true'
CheckJsonText "full-roadmap.json" '"manual_rescue_path_documented": true'
CheckJsonText "full-roadmap.json" '"prior_checker_rerun_instruction_visible": true'
CheckJsonText "full-roadmap.json" '"current_checker_command_visible": true'
CheckJsonText "full-roadmap.json" '"rollback_script_executed": false'
CheckJsonText "full-roadmap.json" '"automatic_rollback_built": false'
CheckJsonText "full-roadmap.json" '"live_rescue_runner_built": false'
CheckJsonText "full-roadmap.json" '"ui_file_overwrite_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "v013 roadmap/manifest update"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-roadmap-manifest-update"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-roadmap-manifest-update-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p0-s11"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p0_s11_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Manifest json/v013-p0-s11-manifest.json"
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\ui\v013-p0-s11-master-home-roadmap-manifest-update.md" "v013-p0-s11 - Roadmap Manifest Update Panel"
CheckText "docs\roadmap\v013-p0-s11-roadmap-manifest-update.md" "v013-p0-s11 Roadmap Manifest Update"
CheckText "docs\roadmap\v013-p0-s11-roadmap-manifest-update.md" "No root-level slice manifest is added."
CheckText "docs\reviews\v013-p0-s11-roadmap-manifest-update-review.md" "v013-p0-s10 is recorded as owner-approved."
CheckText "docs\smoke\v013-p0-s11-roadmap-manifest-update-check.md" "v013-p0-s11 updates roadmap/manifests"
CheckText "docs\progress\v013-p0-s11-evidence.md" "Roadmap JSON: updated."
CheckText "docs\progress\v013-p0-s11-evidence.md" "Root-level slice manifest: not added."
CheckText "docs\evidence\v013-p0-s11-roadmap-manifest-ledger.md" "Roadmap Manifest Ledger"
CheckText "docs\acceptance-tests\v013-p0-s11.md" "Slice: v013-p0-s11 - Update roadmap/manifests"
CheckText "docs\dev-prompts\v013-p0-s11.md" "Add static roadmap/manifest update visibility"
CheckPath "docs\ui\v013-p0-s11-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p0_s11_check.cmd"
CheckPath "scripts\master_system_v013_p0_s11_check.ps1"
CheckPath "Manifest json\v013-p0-s11-manifest.json"
CheckNotPath "v013-p0-s11-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p0_s10_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p0_complete_through": "v013-p0-s12"'
CheckJsonText "full-roadmap.json" '"v013_p0_s11_roadmap_manifest_update_added": true'
CheckJsonText "full-roadmap.json" '"v013_p0_s11_roadmap_manifest_update_mode": "static-v013-roadmap-manifest-update-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p0_s11_manifest": "Manifest json/v013-p0-s11-manifest.json"'
CheckJsonText "full-roadmap.json" '"roadmap_json_updated_v013_p0_s11": true'
CheckJsonText "full-roadmap.json" '"full_roadmap_md_updated_v013_p0_s11": true'
CheckJsonText "full-roadmap.json" '"readme_updated_v013_p0_s11": true'
CheckJsonText "full-roadmap.json" '"slice_manifest_added_v013_p0_s11": true'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added": false'
CheckJsonText "full-roadmap.json" '"smoke_checker_aligned_v013_p0_s11": true'
CheckJsonText "full-roadmap.json" '"v01_checker_aligned_v013_p0_s11": true'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_listener_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "v013 owner approval gate"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-owner-approval-gate"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-owner-approval-gate-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p0-s12"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p0_s12_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Passing checks alone does not approve this gate."
CheckText "apps\master-system\web\routes\master\index.html" "AI must not approve this gate."
CheckText "apps\master-system\web\routes\master\index.html" "Checker scripts must not approve this gate."
CheckText "apps\master-system\web\routes\master\index.html" "The next phase does not begin automatically."
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\ui\v013-p0-s12-master-home-owner-approval-gate.md" "v013-p0-s12 - Owner Approval Gate Panel"
CheckText "docs\governance\v013-p0-s12-owner-approval-gate.md" "v013-p0-s12 Owner Approval Gate"
CheckText "docs\governance\v013-p0-s12-owner-approval-gate.md" "APPROVED: v013-p0-s12"
CheckText "docs\governance\v013-p0-s12-owner-approval-gate.md" "Passing checks alone does not approve this gate."
CheckText "docs\governance\v013-p0-s12-owner-approval-gate.md" "AI must not approve this gate."
CheckText "docs\governance\v013-p0-s12-owner-approval-gate.md" "Checker scripts must not approve this gate."
CheckText "docs\governance\v013-p0-s12-owner-approval-gate.md" "The next phase does not begin automatically."
CheckText "docs\reviews\v013-p0-s12-owner-approval-gate-review.md" "v013-p0-s11 is recorded as owner-approved."
CheckText "docs\smoke\v013-p0-s12-owner-approval-gate-check.md" "v013-p0-s12 adds static owner approval gate visibility"
CheckText "docs\progress\v013-p0-s12-evidence.md" "Owner approval gate panel: added."
CheckText "docs\progress\v013-p0-s12-evidence.md" "Next phase: not started."
CheckText "docs\evidence\v013-p0-s12-owner-approval-ledger.md" "Owner Approval Ledger"
CheckText "docs\acceptance-tests\v013-p0-s12.md" "Slice: v013-p0-s12 - Owner approval gate"
CheckText "docs\dev-prompts\v013-p0-s12.md" "Add the static owner approval gate"
CheckPath "docs\ui\v013-p0-s12-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p0_s12_check.cmd"
CheckPath "scripts\master_system_v013_p0_s12_check.ps1"
CheckPath "Manifest json\v013-p0-s12-manifest.json"
CheckNotPath "v013-p0-s12-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p0_s11_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p0_complete_through": "v013-p0-s12"'
CheckJsonText "full-roadmap.json" '"v013_p0_s12_owner_approval_gate_added": true'
CheckJsonText "full-roadmap.json" '"v013_p0_s12_owner_approval_gate_mode": "static-v013-owner-approval-gate-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p0_s12_manifest": "Manifest json/v013-p0-s12-manifest.json"'
CheckJsonText "full-roadmap.json" '"owner_approval_gate_added_v013_p0_s12": true'
CheckJsonText "full-roadmap.json" '"owner_approval_gate_visible": true'
CheckJsonText "full-roadmap.json" '"owner_approval_phrase_visible": true'
CheckJsonText "full-roadmap.json" '"passing_checks_approval_disabled": true'
CheckJsonText "full-roadmap.json" '"ai_approval_disabled": true'
CheckJsonText "full-roadmap.json" '"checker_script_approval_disabled": true'
CheckJsonText "full-roadmap.json" '"next_phase_started": false'
CheckJsonText "full-roadmap.json" '"v013_p1_started": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_listener_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Foundation files"
CheckPath "README.md"
CheckPath "full-roadmap.md"
CheckPath "full-roadmap.json"
CheckPath "apps\master-system\README.md"
CheckPath "scripts\master_system_v01_check.cmd"
CheckPath "scripts\master_system_v01_check.ps1"

Write-Host ""
Write-Host "Phase locks"
CheckPath "docs\governance\phase-5-approval-lock.md"
CheckPath "docs\governance\phase-6-approval-lock.md"
CheckText "docs\governance\phase-5-approval-lock.md" "Phase 5 is not extended in this slice"
CheckText "docs\governance\phase-6-approval-lock.md" "Phase 6 is not extended in this slice"

Write-Host ""
Write-Host "Core API placeholder contracts"
CheckPath "apps\master-system\api\routes\health\response.json"
CheckPath "apps\master-system\api\routes\master\status\response.json"
CheckPath "apps\master-system\api\routes\master\console\response.json"
CheckPath "apps\master-system\api\routes\master\dev\response.json"
CheckPath "apps\master-system\api\routes\master\ai\response.json"
CheckPath "apps\master-system\api\routes\master\lab\response.json"
CheckPath "apps\master-system\api\routes\master\edge\response.json"
CheckJsonText "apps\master-system\api\routes\health\response.json" '"runtime_implemented": false'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"ai_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"lab_ai_execution_enabled": false'
CheckJsonText "apps\master-system\route-contracts\ai-lab-edge-api-routes.json" '"edge_watchdog_checks_enabled": false'

Write-Host ""
Write-Host "Architecture docs"
CheckPath "docs\architecture\master-system-overview.md"
CheckPath "docs\architecture\environment-boundaries.md"
CheckPath "docs\architecture\client-server-boundary.md"
CheckPath "docs\architecture\data-boundary.md"
CheckPath "docs\architecture\safety-and-approval-boundary.md"
CheckPath "docs\architecture\edge-watchdog-boundary.md"
CheckPath "docs\architecture\master-ai-planned-architecture.md"
CheckPath "docs\architecture\lab-ai-planned-architecture.md"
CheckPath "docs\architecture\local-model-planned-architecture.md"
CheckPath "docs\architecture\ai-handoff-planned-architecture.md"
CheckPath "docs\architecture\ai-risk-and-rollback-planned-architecture.md"
CheckText "docs\architecture\safety-and-approval-boundary.md" "Local -> Master -> Lab -> Thor Approve -> Master -> Local Model"
CheckText "docs\architecture\master-system-overview.md" "Master System is platform-level, not Roadside-only"

Write-Host ""
Write-Host "Current roadmap state"
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"current_status": "ready_for_thor_review"'
CheckJsonText "full-roadmap.json" '"current_phase": "v012-p2"'
CheckJsonText "full-roadmap.json" '"master_system_smoke_check_cmd": "scripts/master_system_smoke_check.cmd"'
CheckJsonText "full-roadmap.json" '"missing_deferred_tracker_v010_p7_s3": "docs/tracking/missing-deferred-tracker.md"'
CheckJsonText "full-roadmap.json" '"thor_approval_gate_v010_p7_s4": "docs/governance/thor-approval-gate.md"'
CheckJsonText "full-roadmap.json" '"release_gate_v010_p7_s5": "docs/releases/v0.1.0-release-gate.md"'
CheckJsonText "full-roadmap.json" '"git_tag_created": false'
CheckJsonText "full-roadmap.json" '"release_published": false'
CheckJsonText "full-roadmap.json" '"deployment_performed": false'
CheckJsonText "full-roadmap.json" '"phase_7_extended": false'
CheckJsonText "full-roadmap.json" '"phase_7_complete_through": "v010-p7-s5"'
CheckJsonText "full-roadmap.json" '"phase_7_lock_candidate": "v010-p7-s6"'
CheckJsonText "full-roadmap.json" '"phase_7_approval_lock": "docs/governance/phase-7-approval-lock.md"'
CheckJsonText "full-roadmap.json" '"current_version": "v012"'
CheckJsonText "full-roadmap.json" '"v010_complete_through": "v010-p7-s6"'
CheckJsonText "full-roadmap.json" '"v0_1_0_docs_reviewed": true'
CheckJsonText "full-roadmap.json" '"v0_1_0_doc_review_v011_p0_s1": "docs/reviews/v0.1.0-doc-review.md"'
CheckJsonText "full-roadmap.json" '"v0_1_0_wording_gaps_identified": true'
CheckJsonText "full-roadmap.json" '"wording_fixes_applied": false'
CheckJsonText "full-roadmap.json" '"v0_1_0_wording_gaps_v011_p0_s2": "docs/reviews/v0.1.0-wording-gaps.md"'
CheckJsonText "full-roadmap.json" '"platform_level_naming_confirmed": true'
CheckJsonText "full-roadmap.json" '"naming_fixes_applied": false'
CheckJsonText "full-roadmap.json" '"file_renames_applied": false'
CheckJsonText "full-roadmap.json" '"platform_level_naming_confirmation_v011_p0_s3": "docs/reviews/platform-level-naming-confirmation.md"'
CheckJsonText "full-roadmap.json" '"no_roadside_only_wording_confirmed": true'
CheckJsonText "full-roadmap.json" '"roadside_only_scope_change_applied": false'
CheckJsonText "full-roadmap.json" '"no_roadside_only_wording_confirmation_v011_p0_s4": "docs/reviews/no-roadside-only-wording-confirmation.md"'
CheckJsonText "full-roadmap.json" '"v011_p0_thor_approval_to_begin_gate": true'
CheckJsonText "full-roadmap.json" '"next_phase_started": false'
CheckJsonText "full-roadmap.json" '"runtime_work_started": false'
CheckJsonText "full-roadmap.json" '"v011_p0_thor_approval_to_begin_gate": "docs/governance/v011-p0-thor-approval-to-begin.md"'
CheckJsonText "full-roadmap.json" '"readme_updated_v011_p1_s1": true'
CheckJsonText "full-roadmap.json" '"architecture_docs_updated_v011_p1_s2": true'
CheckJsonText "full-roadmap.json" '"ai_docs_updated_v011_p1_s3": true'
CheckJsonText "full-roadmap.json" '"edge_node_docs_updated_v011_p1_s4": true'
CheckJsonText "full-roadmap.json" '"roadmap_docs_updated_v011_p1_s5": true'
CheckJsonText "full-roadmap.json" '"v011_p1_phase_1_approval_lock": true'
CheckJsonText "full-roadmap.json" '"doc_smoke_checks_ready_v011_p2_s1": true'
CheckJsonText "full-roadmap.json" '"missing_text_fixes_recorded_v011_p2_s2": true'
CheckJsonText "full-roadmap.json" '"acceptance_checklist_updated_v011_p2_s3": true'
CheckJsonText "full-roadmap.json" '"release_evidence_recorded_v011_p2_s4": true'
CheckJsonText "full-roadmap.json" '"thor_approval_gate_recorded_v011_p2_s5": true'
CheckJsonText "full-roadmap.json" '"v011_p2_phase_2_approval_lock": true'
CheckJsonText "full-roadmap.json" '"placeholder_pages_review_started_v012_p0_s1": true'
CheckJsonText "full-roadmap.json" '"placeholder_page_gaps_recorded_v012_p0_s2": true'
CheckJsonText "full-roadmap.json" '"owner_decision_gate_recorded_v012_p0_s3": true'
CheckJsonText "full-roadmap.json" '"disabled_automation_warnings_confirmed_v012_p0_s4": true'
CheckJsonText "full-roadmap.json" '"thor_approval_to_begin_gate_v012_p0_s5": true'
CheckJsonText "full-roadmap.json" '"v012_p0_phase_0_approval_lock": true'
CheckJsonText "full-roadmap.json" '"master_routes_normalized_v012_p1_s1": true'
CheckJsonText "full-roadmap.json" '"route_normalization_gaps_recorded_v012_p1_s2": true'
CheckJsonText "full-roadmap.json" '"owner_decision_gate_recorded_v012_p1_s3": true'
CheckJsonText "full-roadmap.json" '"expanded_build_depth_roadmap_rule_adopted_v012_p1_s4": true'
CheckJsonText "full-roadmap.json" '"first_visible_code_phase_candidates_mapped_v012_p1_s5": true'
CheckJsonText "full-roadmap.json" '"v012_p1_phase_1_approval_lock": true'
CheckJsonText "full-roadmap.json" '"first_visible_code_phase_plan_recorded_v012_p2_s1": true'
CheckJsonText "full-roadmap.json" '"first_visible_code_target_chosen": true'
CheckJsonText "full-roadmap.json" '"first_static_master_screen_scaffold_added_v012_p2_s3": true'
CheckJsonText "full-roadmap.json" '"static_master_home_navigation_added_v012_p2_s4": true'
CheckJsonText "full-roadmap.json" '"static_master_home_empty_state_added_v012_p2_s5": true'
CheckJsonText "full-roadmap.json" '"static_master_home_fixture_cards_added_v012_p2_s6": true'
CheckJsonText "full-roadmap.json" '"static_master_home_disabled_controls_added_v012_p2_s7": true'
CheckJsonText "full-roadmap.json" '"static_master_home_error_offline_copy_added_v012_p2_s8": true'
CheckJsonText "full-roadmap.json" '"static_master_home_visual_inspection_checklist_added_v012_p2_s9": true'
CheckJsonText "full-roadmap.json" '"visual_inspection_checklist_added": true'
CheckJsonText "full-roadmap.json" '"visual_inspection_mode": "static-file-preview"'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_plan_added_to_roadmap": true'
CheckJsonText "full-roadmap.json" '"future_localhost_route_phase": "v020-p0"'
CheckJsonText "full-roadmap.json" '"future_canonical_localhost_route": "/master"'
CheckJsonText "full-roadmap.json" '"v020-p0"'
CheckJsonText "full-roadmap.json" '"Localhost Route / Server Boundary Planning"'
CheckJsonText "full-roadmap.json" '"/master-home"'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s9_fix1_manifest": "Manifest json/v012-p2-s9-fix1-manifest.json"'
CheckJsonText "full-roadmap.json" '"localhost_route_planned_after_static_foundation": true'
CheckJsonText "full-roadmap.json" '"future_canonical_localhost_route": "/master"'
CheckJsonText "full-roadmap.json" '"smoke_checks_added_for_p2_static_page": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s9_manifest": "Manifest json/v012-p2-s9-manifest.json"'
CheckJsonText "full-roadmap.json" '"error_offline_copy_added": true'
CheckJsonText "full-roadmap.json" '"error_offline_copy_mode": "static-review-only-fail-closed"'
CheckJsonText "full-roadmap.json" '"visual_inspection_checklist_added": true'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s8_manifest": "Manifest json/v012-p2-s8-manifest.json"'
CheckJsonText "full-roadmap.json" '"disabled_controls_added": true'
CheckJsonText "full-roadmap.json" '"disabled_controls_mode": "disabled-review-only-no-live-action"'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"error_offline_copy_added": true'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s7_manifest": "Manifest json/v012-p2-s7-manifest.json"'
CheckJsonText "full-roadmap.json" '"fixture_data_added": true'
CheckJsonText "full-roadmap.json" '"fixture_data_file": "apps/master-system/web/fixtures/v012-p2-s6-master-home-cards.json"'
CheckJsonText "full-roadmap.json" '"fixture_backed_cards_added": true'
CheckJsonText "full-roadmap.json" '"fixture_backed_cards_mode": "fixture-backed-read-only-no-live-data"'
CheckJsonText "full-roadmap.json" '"disabled_controls_added": true'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s6_manifest": "Manifest json/v012-p2-s6-manifest.json"'
CheckJsonText "full-roadmap.json" '"empty_state_added": true'
CheckJsonText "full-roadmap.json" '"empty_state_mode": "static-no-live-data"'
CheckJsonText "full-roadmap.json" '"fixture_data_added": true'
CheckJsonText "full-roadmap.json" '"fixture_backed_cards_added": true'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s5_manifest": "Manifest json/v012-p2-s5-manifest.json"'
CheckJsonText "full-roadmap.json" '"navigation_entry_added": true'
CheckJsonText "full-roadmap.json" '"navigation_entry_mode": "static-no-live-action"'
CheckJsonText "full-roadmap.json" '"empty_state_added": true'
CheckJsonText "full-roadmap.json" '"fixture_data_added": true'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s4_manifest": "Manifest json/v012-p2-s4-manifest.json"'
CheckJsonText "full-roadmap.json" '"first_visible_code_implementation_started": true'
CheckJsonText "full-roadmap.json" '"visible_code_added": true'
CheckJsonText "full-roadmap.json" '"static_screen_scaffold_added": true'
CheckJsonText "full-roadmap.json" '"static_screen_scaffold_file": "apps/master-system/web/routes/master/index.html"'
CheckJsonText "full-roadmap.json" '"navigation_entry_added": true'
CheckJsonText "full-roadmap.json" '"fixture_data_added": true'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s3_manifest": "Manifest json/v012-p2-s3-manifest.json"'
CheckJsonText "full-roadmap.json" '"first_visible_code_target": "Master System Home"'
CheckJsonText "full-roadmap.json" '"first_visible_code_route": "/master"'
CheckJsonText "full-roadmap.json" '"first_visible_code_file_target": "apps/master-system/web/routes/master/index.html"'
CheckJsonText "full-roadmap.json" '"first_visible_code_implementation_started": true'
CheckJsonText "full-roadmap.json" '"visible_code_added": true'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s2_manifest": "Manifest json/v012-p2-s2-manifest.json"'
CheckJsonText "full-roadmap.json" '"first_visible_static_master_build_phase_started": true'
CheckJsonText "full-roadmap.json" '"first_visible_code_target_chosen": true'
CheckJsonText "full-roadmap.json" '"first_static_master_screen_scaffold_added_v012_p2_s3": true'
CheckJsonText "full-roadmap.json" '"static_master_home_navigation_added_v012_p2_s4": true'
CheckJsonText "full-roadmap.json" '"static_master_home_empty_state_added_v012_p2_s5": true'
CheckJsonText "full-roadmap.json" '"static_master_home_fixture_cards_added_v012_p2_s6": true'
CheckJsonText "full-roadmap.json" '"static_master_home_disabled_controls_added_v012_p2_s7": true'
CheckJsonText "full-roadmap.json" '"static_master_home_error_offline_copy_added_v012_p2_s8": true'
CheckJsonText "full-roadmap.json" '"static_master_home_visual_inspection_checklist_added_v012_p2_s9": true'
CheckJsonText "full-roadmap.json" '"visual_inspection_checklist_added": true'
CheckJsonText "full-roadmap.json" '"visual_inspection_mode": "static-file-preview"'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_plan_added_to_roadmap": true'
CheckJsonText "full-roadmap.json" '"future_localhost_route_phase": "v020-p0"'
CheckJsonText "full-roadmap.json" '"future_canonical_localhost_route": "/master"'
CheckJsonText "full-roadmap.json" '"v020-p0"'
CheckJsonText "full-roadmap.json" '"Localhost Route / Server Boundary Planning"'
CheckJsonText "full-roadmap.json" '"/master-home"'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s9_fix1_manifest": "Manifest json/v012-p2-s9-fix1-manifest.json"'
CheckJsonText "full-roadmap.json" '"localhost_route_planned_after_static_foundation": true'
CheckJsonText "full-roadmap.json" '"future_canonical_localhost_route": "/master"'
CheckJsonText "full-roadmap.json" '"smoke_checks_added_for_p2_static_page": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s9_manifest": "Manifest json/v012-p2-s9-manifest.json"'
CheckJsonText "full-roadmap.json" '"error_offline_copy_added": true'
CheckJsonText "full-roadmap.json" '"error_offline_copy_mode": "static-review-only-fail-closed"'
CheckJsonText "full-roadmap.json" '"visual_inspection_checklist_added": true'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s8_manifest": "Manifest json/v012-p2-s8-manifest.json"'
CheckJsonText "full-roadmap.json" '"disabled_controls_added": true'
CheckJsonText "full-roadmap.json" '"disabled_controls_mode": "disabled-review-only-no-live-action"'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"error_offline_copy_added": true'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s7_manifest": "Manifest json/v012-p2-s7-manifest.json"'
CheckJsonText "full-roadmap.json" '"fixture_data_added": true'
CheckJsonText "full-roadmap.json" '"fixture_data_file": "apps/master-system/web/fixtures/v012-p2-s6-master-home-cards.json"'
CheckJsonText "full-roadmap.json" '"fixture_backed_cards_added": true'
CheckJsonText "full-roadmap.json" '"fixture_backed_cards_mode": "fixture-backed-read-only-no-live-data"'
CheckJsonText "full-roadmap.json" '"disabled_controls_added": true'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s6_manifest": "Manifest json/v012-p2-s6-manifest.json"'
CheckJsonText "full-roadmap.json" '"empty_state_added": true'
CheckJsonText "full-roadmap.json" '"empty_state_mode": "static-no-live-data"'
CheckJsonText "full-roadmap.json" '"fixture_data_added": true'
CheckJsonText "full-roadmap.json" '"fixture_backed_cards_added": true'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s5_manifest": "Manifest json/v012-p2-s5-manifest.json"'
CheckJsonText "full-roadmap.json" '"navigation_entry_added": true'
CheckJsonText "full-roadmap.json" '"navigation_entry_mode": "static-no-live-action"'
CheckJsonText "full-roadmap.json" '"empty_state_added": true'
CheckJsonText "full-roadmap.json" '"fixture_data_added": true'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s4_manifest": "Manifest json/v012-p2-s4-manifest.json"'
CheckJsonText "full-roadmap.json" '"first_visible_code_implementation_started": true'
CheckJsonText "full-roadmap.json" '"visible_code_added": true'
CheckJsonText "full-roadmap.json" '"static_screen_scaffold_added": true'
CheckJsonText "full-roadmap.json" '"static_screen_scaffold_file": "apps/master-system/web/routes/master/index.html"'
CheckJsonText "full-roadmap.json" '"navigation_entry_added": true'
CheckJsonText "full-roadmap.json" '"fixture_data_added": true'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s3_manifest": "Manifest json/v012-p2-s3-manifest.json"'
CheckJsonText "full-roadmap.json" '"first_visible_code_implementation_started": true'
CheckJsonText "full-roadmap.json" '"visible_code_added": true'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p2_s1_manifest": "Manifest json/v012-p2-s1-manifest.json"'
CheckJsonText "full-roadmap.json" '"v012_p1_complete_through": "v012-p1-s5"'
CheckJsonText "full-roadmap.json" '"v012_p2_prepared_locked": true'
CheckJsonText "full-roadmap.json" '"next_phase_started": false'
CheckJsonText "full-roadmap.json" '"visible_code_implementation_started": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p1_s6_manifest": "Manifest json/v012-p1-s6-manifest.json"'
CheckJsonText "full-roadmap.json" '"recommended_first_visible_code_phase": "v012-p2 - First Visible Static /master Build"'
CheckJsonText "full-roadmap.json" '"recommended_first_visible_code_slice": "v012-p2-s1 - First visible-code phase plan"'
CheckJsonText "full-roadmap.json" '"visible_code_implementation_started": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p1_s5_manifest": "Manifest json/v012-p1-s5-manifest.json"'
CheckJsonText "full-roadmap.json" '"original_roadmap_spine_preserved": true'
CheckJsonText "full-roadmap.json" '"versions_may_expand_phases_as_needed": true'
CheckJsonText "full-roadmap.json" '"phases_may_expand_to_10_20_slices": true'
CheckJsonText "full-roadmap.json" '"coding_heavy_phases_may_expand_to_20_plus_slices": true'
CheckJsonText "full-roadmap.json" '"coding_allowed_only_within_version_safety_level": true'
CheckJsonText "full-roadmap.json" '"documentation_only_is_not_enough_rule_recorded": true'
CheckJsonText "full-roadmap.json" '"visible_code_implementation_started": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p1_s4_manifest": "Manifest json/v012-p1-s4-manifest.json"'
CheckJsonText "full-roadmap.json" '"visible_code_timing_note_recorded_v012_p1_s3": true'
CheckJsonText "full-roadmap.json" '"visible_code_implementation_started": false'
CheckJsonText "full-roadmap.json" '"runtime_router_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_listener_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p1_s3_manifest": "Manifest json/v012-p1-s3-manifest.json"'
CheckJsonText "full-roadmap.json" '"master_route_gap_contract_created": true'
CheckJsonText "full-roadmap.json" '"canonical_master_route_prefix": "/master"'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_listener_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added": false'
CheckJsonText "full-roadmap.json" '"v012_p1_s2_manifest": "Manifest json/v012-p1-s2-manifest.json"' 
CheckJsonText "apps\master-system\web\route-contracts\master-route-normalization-gaps.json" '"route_prefix": "/master"'
CheckJsonText "apps\master-system\web\route-contracts\master-route-normalization-gaps.json" '"runtime_implemented": false'
CheckJsonText "apps\master-system\web\route-contracts\master-route-normalization-gaps.json" '"api_route_added": false'
CheckJsonText "apps\master-system\web\route-contracts\master-route-normalization-gaps.json" '"automation_enabled": false'
CheckJsonText "apps\master-system\web\route-contracts\master-route-normalization-gaps.json" '"dangerous_automation_built": false'
CheckJsonText "full-roadmap.json" '"canonical_master_route_prefix": "/master"'
CheckJsonText "full-roadmap.json" '"master_route_contract_created": true'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_listener_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added": false'
CheckJsonText "full-roadmap.json" '"v012_p1_s1_manifest": "Manifest json/v012-p1-s1-manifest.json"' 
CheckJsonText "apps\master-system\web\route-contracts\master-route-normalization.json" '"route_prefix": "/master"'
CheckJsonText "apps\master-system\web\route-contracts\master-route-normalization.json" '"runtime_implemented": false'
CheckJsonText "apps\master-system\web\route-contracts\master-route-normalization.json" '"api_route_added": false'
CheckJsonText "apps\master-system\web\route-contracts\master-route-normalization.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"v012_p0_complete_through": "v012-p0-s5"'
CheckJsonText "full-roadmap.json" '"phase_0_approval_lock_locked": false'
CheckJsonText "full-roadmap.json" '"next_phase_started": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"dangerous_automation_built": false'
CheckJsonText "full-roadmap.json" '"placeholder_page_implementation_started": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added": false'
CheckJsonText "full-roadmap.json" '"v012_p0_s6_manifest": "Manifest json/v012-p0-s6-manifest.json"'
CheckJsonText "full-roadmap.json" '"thor_approval_to_begin_locked": false'
CheckJsonText "full-roadmap.json" '"next_phase_started": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"dangerous_automation_built": false'
CheckJsonText "full-roadmap.json" '"placeholder_page_implementation_started": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added": false'
CheckJsonText "full-roadmap.json" '"v012_p0_s5_manifest": "Manifest json/v012-p0-s5-manifest.json"'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"automation_created": false'
CheckJsonText "full-roadmap.json" '"automation_run": false'
CheckJsonText "full-roadmap.json" '"dangerous_automation_built": false'
CheckJsonText "full-roadmap.json" '"service_restart_built": false'
CheckJsonText "full-roadmap.json" '"self_healing_built": false'
CheckJsonText "full-roadmap.json" '"edge_watchdog_runtime_built": false'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added": false'
CheckJsonText "full-roadmap.json" '"v012_p0_s4_manifest": "Manifest json/v012-p0-s4-manifest.json"'
CheckJsonText "full-roadmap.json" '"owner_decision_gate_locked": false'
CheckJsonText "full-roadmap.json" '"manifest_json_folder_convention": "Manifest json"'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added": false'
CheckJsonText "full-roadmap.json" '"placeholder_page_implementation_started": false'
CheckJsonText "full-roadmap.json" '"ui_runtime_behavior_added": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"v012_p0_s3_manifest": "Manifest json/v012-p0-s3-manifest.json"'
CheckJsonText "full-roadmap.json" '"manifest_json_folder_convention": "Manifest json"'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added": false'
CheckJsonText "full-roadmap.json" '"placeholder_page_implementation_started": false'
CheckJsonText "full-roadmap.json" '"ui_runtime_behavior_added": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"v012_p0_s2_manifest": "Manifest json/v012-p0-s2-manifest.json"'
CheckJsonText "full-roadmap.json" '"placeholder_page_implementation_started": false'
CheckJsonText "full-roadmap.json" '"ui_runtime_behavior_added": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"runtime_work_started": false'
CheckJsonText "full-roadmap.json" '"v012_p0_s1_placeholder_pages_review": "docs/placeholder-pages/v012-p0-s1-placeholder-pages-review.md"'
CheckJsonText "full-roadmap.json" '"v011_p2_complete_through": "v011-p2-s5"'
CheckJsonText "full-roadmap.json" '"next_phase_started": false'
CheckJsonText "full-roadmap.json" '"release_acceptance_granted": false'
CheckJsonText "full-roadmap.json" '"git_tag_created": false'
CheckJsonText "full-roadmap.json" '"release_published": false'
CheckJsonText "full-roadmap.json" '"deployment_performed": false'
CheckJsonText "full-roadmap.json" '"v011_p2_phase_2_approval_lock": "docs/governance/v011-p2-phase-2-approval-lock.md"'
CheckJsonText "full-roadmap.json" '"thor_approval_gate_locked": false'
CheckJsonText "full-roadmap.json" '"release_acceptance_granted": false'
CheckJsonText "full-roadmap.json" '"runtime_acceptance_granted": false'
CheckJsonText "full-roadmap.json" '"deployment_acceptance_granted": false'
CheckJsonText "full-roadmap.json" '"git_tag_created": false'
CheckJsonText "full-roadmap.json" '"release_published": false'
CheckJsonText "full-roadmap.json" '"deployment_performed": false'
CheckJsonText "full-roadmap.json" '"v011_p2_s5_thor_approval_gate": "docs/governance/v011-p2-s5-thor-approval-gate.md"'
CheckJsonText "full-roadmap.json" '"release_acceptance_granted": false'
CheckJsonText "full-roadmap.json" '"runtime_acceptance_granted": false'
CheckJsonText "full-roadmap.json" '"deployment_acceptance_granted": false'
CheckJsonText "full-roadmap.json" '"git_tag_created": false'
CheckJsonText "full-roadmap.json" '"release_published": false'
CheckJsonText "full-roadmap.json" '"deployment_performed": false'
CheckJsonText "full-roadmap.json" '"v011_p2_s4_release_evidence_record": "docs/evidence/v011-p2-s4-release-evidence-record.md"'
CheckJsonText "full-roadmap.json" '"owner_final_acceptance_required": true'
CheckJsonText "full-roadmap.json" '"release_acceptance_granted": false'
CheckJsonText "full-roadmap.json" '"runtime_acceptance_granted": false'
CheckJsonText "full-roadmap.json" '"deployment_acceptance_granted": false'
CheckJsonText "full-roadmap.json" '"v011_owner_acceptance_checklist": "docs/acceptance-tests/v011-owner-acceptance-checklist.md"'
CheckJsonText "full-roadmap.json" '"blocking_missing_text_fix_applied": false'
CheckJsonText "full-roadmap.json" '"broad_documentation_rewrite_applied": false'
CheckJsonText "full-roadmap.json" '"roadside_only_scope_correction_applied": false'
CheckJsonText "full-roadmap.json" '"platform_naming_correction_applied": false'
CheckJsonText "full-roadmap.json" '"v011_p2_s2_missing_text_fixes_record": "docs/validation/v011-p2-s2-missing-text-fixes-record.md"'
CheckJsonText "full-roadmap.json" '"doc_smoke_checks_owner_run_required": true'
CheckJsonText "full-roadmap.json" '"v011_p2_s1_doc_smoke_check_plan": "docs/smoke/v011-p2-s1-doc-smoke-check-plan.md"'
CheckJsonText "full-roadmap.json" '"v011_p1_complete_through": "v011-p1-s5"'
CheckJsonText "full-roadmap.json" '"next_phase_started": false'
CheckJsonText "full-roadmap.json" '"v011_p1_phase_1_approval_lock": "docs/governance/v011-p1-phase-1-approval-lock.md"'
CheckJsonText "full-roadmap.json" '"roadmap_entries_are_permission_to_build": false'
CheckJsonText "full-roadmap.json" '"next_slices_begin_automatically": false'
CheckJsonText "full-roadmap.json" '"v011_roadmap_docs_update": "docs/roadmap/v011-roadmap-docs-update.md"'
CheckJsonText "full-roadmap.json" '"edge_watchdog_runtime_built": false'
CheckJsonText "full-roadmap.json" '"monitoring_runtime_built": false'
CheckJsonText "full-roadmap.json" '"alert_runtime_built": false'
CheckJsonText "full-roadmap.json" '"pi_service_built": false'
CheckJsonText "full-roadmap.json" '"outage_detection_runtime_built": false'
CheckJsonText "full-roadmap.json" '"service_restart_built": false'
CheckJsonText "full-roadmap.json" '"self_healing_built": false'
CheckJsonText "full-roadmap.json" '"v011_p1_s4_edge_node_docs_update_review": "docs/reviews/v011-p1-s4-edge-node-docs-update-review.md"'
CheckJsonText "full-roadmap.json" '"ai_execution_built": false'
CheckJsonText "full-roadmap.json" '"model_calls_built": false'
CheckJsonText "full-roadmap.json" '"memory_writes_built": false'
CheckJsonText "full-roadmap.json" '"local_model_updates_built": false'
CheckJsonText "full-roadmap.json" '"v011_p1_s3_ai_docs_update_review": "docs/reviews/v011-p1-s3-ai-docs-update-review.md"'
CheckJsonText "full-roadmap.json" '"v011_p1_s2_architecture_update_review": "docs/reviews/v011-p1-s2-architecture-update-review.md"'
CheckJsonText "full-roadmap.json" '"v011_p1_s1_readme_update_review": "docs/reviews/v011-p1-s1-readme-update-review.md"'



CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 1 foundation confirmation"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p1-foundation-confirmation"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p1-transition-confirmation-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p0-s12 is recorded as owner-approved and Phase 0 gate-approved."
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p1-s1"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p1_s1_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built here."
CheckText "docs\ui\v013-p1-s1-master-home-foundation-confirmation.md" "v013-p1-s1 - Phase 1 Foundation Confirmation Panel"
CheckText "docs\governance\v013-p1-s1-static-foundation-confirmation.md" "v013-p1-s1 Static Foundation Confirmation"
CheckText "docs\governance\v013-p1-s1-static-foundation-confirmation.md" "v013-p1 is now active only because Thor explicitly proceeded after approving v013-p0-s12."
CheckText "docs\reviews\v013-p1-s1-static-foundation-confirmation-review.md" "v013-p0-s12 is recorded as owner-approved."
CheckText "docs\smoke\v013-p1-s1-confirmation-check.md" "v013-p1-s1 confirms the static foundation chain after the v013-p0 owner gate."
CheckText "docs\progress\v013-p1-s1-evidence.md" "v013-p0 owner gate: confirmed."
CheckText "docs\progress\v013-p1-s1-evidence.md" "Dev Dashboard runtime: not built."
CheckText "docs\acceptance-tests\v013-p1-s1.md" "Slice: v013-p1-s1 - Confirm finish static foundation, evidence, smoke checks, rollback notes, and v0.1 lock"
CheckText "docs\dev-prompts\v013-p1-s1.md" 'Confirm the static foundation, evidence, smoke checks, rollback/rescue notes, and v0.1 lock after `v013-p0-s12` owner approval'
CheckText "docs\fixes\v013-p1-s1-fix1-checker-alignment.md" "v013-p1-s1-fix1 - checker alignment"
CheckText "docs\fixes\v013-p1-s1-fix1-checker-alignment.md" "PowerShell backtick literal issue fixed"
CheckText "docs\fixes\v013-p1-s1-fix1-checker-alignment.md" "v013-p1-s1 remains the current review slice"
CheckText "docs\smoke\v013-p1-s1-fix1-checker-alignment-check.md" "Checker expectation aligned"
CheckPath "scripts\master_system_v013_p1_s1_fix1_check.cmd"
CheckPath "scripts\master_system_v013_p1_s1_fix1_check.ps1"
CheckPath "Manifest json\v013-p1-s1-fix1-manifest.json"
CheckNotPath "v013-p1-s1-fix1-manifest.json"
CheckJsonText "full-roadmap.json" '"v013_p1_s1_fix1_checker_alignment": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s1_fix1_manifest": "Manifest json/v013-p1-s1-fix1-manifest.json"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'

CheckPath "docs\ui\v013-p1-s1-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p1_s1_check.cmd"
CheckPath "scripts\master_system_v013_p1_s1_check.ps1"
CheckPath "Manifest json\v013-p1-s1-manifest.json"
CheckNotPath "v013-p1-s1-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p0_s12_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p0_complete_through": "v013-p0-s12"'
CheckJsonText "full-roadmap.json" '"v013_p1_started_by_owner_after_p0_gate": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s1_static_foundation_confirmation_added": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s1_foundation_confirmation_mode": "static-v013-p1-transition-confirmation-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p1_s1_manifest": "Manifest json/v013-p1-s1-manifest.json"'
CheckJsonText "full-roadmap.json" '"static_foundation_confirmed_v013_p1_s1": true'
CheckJsonText "full-roadmap.json" '"evidence_confirmed_v013_p1_s1": true'
CheckJsonText "full-roadmap.json" '"smoke_checks_confirmed_v013_p1_s1": true'
CheckJsonText "full-roadmap.json" '"rollback_rescue_notes_confirmed_v013_p1_s1": true'
CheckJsonText "full-roadmap.json" '"v01_lock_chain_confirmed_v013_p1_s1": true'
CheckJsonText "full-roadmap.json" '"phase_0_owner_gate_confirmed_v013_p1_s1": true'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 1 safety boundary definition"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p1-safety-boundary"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p1-safety-boundary-definition-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s1 is recorded as owner-approved after fix1."
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p1-s2"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p1_s2_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Allowed work must remain static, direct-file safe, read-only, and owner-reviewed."
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\ui\v013-p1-s2-master-home-safety-boundary.md" "v013-p1-s2 - Phase 1 Safety Boundary Panel"
CheckText "docs\governance\v013-p1-s2-safety-boundary.md" "v013-p1-s2 Safety Boundary"
CheckText "docs\governance\v013-p1-s2-safety-boundary.md" "Allowed work must remain static, direct-file safe, read-only, and owner-reviewed."
CheckText "docs\governance\v013-p1-s2-safety-boundary.md" "Locked work stays not built until a future owner-approved slice explicitly allows it."
CheckText "docs\reviews\v013-p1-s2-safety-boundary-review.md" "v013-p1-s1 is recorded as owner-approved after fix1."
CheckText "docs\smoke\v013-p1-s2-safety-boundary-check.md" "v013-p1-s2 defines the Phase 1 safety boundary."
CheckText "docs\progress\v013-p1-s2-evidence.md" "Safety boundary: defined."
CheckText "docs\progress\v013-p1-s2-evidence.md" "Dev Dashboard runtime: not built."
CheckText "docs\acceptance-tests\v013-p1-s2.md" "Slice: v013-p1-s2 - Define safety boundary"
CheckText "docs\dev-prompts\v013-p1-s2.md" "Define the v013 Phase 1 safety boundary before any Phase 1 not-allowed-work or build/update increment proceeds."
CheckPath "docs\ui\v013-p1-s2-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p1_s2_check.cmd"
CheckPath "scripts\master_system_v013_p1_s2_check.ps1"
CheckPath "Manifest json\v013-p1-s2-manifest.json"
CheckNotPath "v013-p1-s2-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p1_s1_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p1_complete_through": "v013-p1-s12"'
CheckJsonText "full-roadmap.json" '"v013_p1_s2_safety_boundary_defined": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s2_safety_boundary_mode": "static-v013-p1-safety-boundary-definition-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p1_s2_manifest": "Manifest json/v013-p1-s2-manifest.json"'
CheckJsonText "full-roadmap.json" '"allowed_work_v013_p1_s2"'
CheckJsonText "full-roadmap.json" '"locked_work_v013_p1_s2"'
CheckJsonText "full-roadmap.json" '"static text"'
CheckJsonText "full-roadmap.json" '"Dev Dashboard runtime"'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p1-s3 not-allowed work"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 1 not-allowed work definition"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p1-not-allowed-work"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p1-not-allowed-work-definition-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s2 is recorded as owner-approved after fix1."
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p1-s3"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p1_s3_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime or runtime dashboard behavior."
CheckText "docs\ui\v013-p1-s3-master-home-not-allowed-work.md" "v013-p1-s3 - Phase 1 Not-Allowed Work Panel"
CheckText "docs\governance\v013-p1-s3-not-allowed-work.md" "v013-p1-s3 Not-Allowed Work Boundary"
CheckText "docs\governance\v013-p1-s3-not-allowed-work.md" "No API route is added in this slice."
CheckText "docs\reviews\v013-p1-s3-not-allowed-work-review.md" "v013-p1-s2 is recorded as owner-approved after fix1."
CheckText "docs\smoke\v013-p1-s3-not-allowed-work-check.md" "v013-p1-s3 defines the Phase 1 not-allowed work boundary."
CheckText "docs\progress\v013-p1-s3-evidence.md" "Runtime dashboard behavior: not built."
CheckText "docs\progress\v013-p1-s3-evidence.md" "Static text: allowed."
CheckText "docs\acceptance-tests\v013-p1-s3.md" "Slice: v013-p1-s3 - Define not-allowed work"
CheckText "docs\dev-prompts\v013-p1-s3.md" "Define Phase 1 not-allowed work before any Phase 1 file, route, document, or build/update mapping proceeds."
CheckPath "docs\ui\v013-p1-s3-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p1_s3_check.cmd"
CheckPath "scripts\master_system_v013_p1_s3_check.ps1"
CheckPath "Manifest json\v013-p1-s3-manifest.json"
CheckNotPath "v013-p1-s3-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p1_s2_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p1_complete_through": "v013-p1-s12"'
CheckJsonText "full-roadmap.json" '"v013_p1_s3_not_allowed_work_defined": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s3_not_allowed_work_mode": "static-v013-p1-not-allowed-work-definition-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p1_s3_manifest": "Manifest json/v013-p1-s3-manifest.json"'
CheckJsonText "full-roadmap.json" '"not_allowed_work_v013_p1_s3"'
CheckJsonText "full-roadmap.json" '"runtime dashboard behavior"'
CheckJsonText "full-roadmap.json" '"Dev Dashboard runtime"'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p1-s3-fix1 roadmap checker alignment"
CheckText "docs\fixes\v013-p1-s3-fix1-roadmap-checker-alignment.md" "v013-p1-s3-fix1 - Roadmap Checker Alignment"
CheckText "docs\fixes\v013-p1-s3-fix1-roadmap-checker-alignment.md" '"v013_p1_complete_through": "v013-p1-s2"'
CheckText "docs\smoke\v013-p1-s3-fix1-roadmap-checker-alignment-check.md" "Roadmap checker alignment fix recorded."
CheckText "docs\reviews\v013-p1-s3-fix1-roadmap-checker-alignment-review.md" "Both checkers now expect the correct approved carry-forward value"
CheckText "docs\progress\v013-p1-s3-fix1-evidence.md" 'Roadmap state preserved: `v013-p1-s3` remains the current review slice.'
CheckPath "Manifest json\v013-p1-s3-fix1-manifest.json"
CheckNotPath "v013-p1-s3-fix1-manifest.json"
CheckJsonText "full-roadmap.json" '"v013_p1_s3_fix1_checker_alignment_added": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s3_fix1_manifest": "Manifest json/v013-p1-s3-fix1-manifest.json"'
CheckJsonText "full-roadmap.json" '"v013_p1_s3_fix1_complete_through_checker_aligned": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s3_fix1_mode": "checker-alignment-only-no-runtime"'

Write-Host ""
Write-Host "Checking v013-p1-s3-fix2 checker quote alignment"
CheckText "docs\fixes\v013-p1-s3-fix2-checker-quote-alignment.md" "v013-p1-s3-fix2 - Checker Quote Alignment"
CheckText "docs\fixes\v013-p1-s3-fix2-checker-quote-alignment.md" "PowerShell checker string quoting"
CheckText "docs\smoke\v013-p1-s3-fix2-checker-quote-alignment-check.md" "Checker quote alignment fix recorded."
CheckText "docs\reviews\v013-p1-s3-fix2-checker-quote-alignment-review.md" "The current review slice remains"
CheckText "docs\progress\v013-p1-s3-fix2-evidence.md" "Roadmap state preserved: v013-p1-s3 remains the current review slice."
CheckPath "Manifest json\v013-p1-s3-fix2-manifest.json"
CheckNotPath "v013-p1-s3-fix2-manifest.json"
CheckJsonText "full-roadmap.json" '"v013_p1_s3_fix2_checker_quote_alignment_added": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s3_fix2_manifest": "Manifest json/v013-p1-s3-fix2-manifest.json"'
CheckJsonText "full-roadmap.json" '"v013_p1_s3_fix2_backtick_checker_quoted_safely": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s3_fix2_mode": "checker-quote-alignment-only-no-runtime"'


Write-Host ""

Write-Host ""
Write-Host "Checking v013-p1-s4 affected files routes docs map"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 1 affected files/routes/docs map"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p1-affected-map"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p1-affected-files-routes-docs-map-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s3 is recorded as owner-approved after fix2."
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p1-s4"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p1_s4_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "apps/master-system/web/routes/master/index.html"
CheckText "apps\master-system\web\routes\master\index.html" "No localhost route is created."
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\ui\v013-p1-s4-master-home-affected-map.md" "v013-p1-s4 - Phase 1 Affected Files Routes Docs Map"
CheckText "docs\governance\v013-p1-s4-affected-files-routes-docs.md" "v013-p1-s4 Affected Files Routes Docs Map"
CheckText "docs\governance\v013-p1-s4-affected-files-routes-docs.md" "No scaffold build begins in this slice."
CheckText "docs\reviews\v013-p1-s4-affected-map-review.md" "v013-p1-s3 is recorded as owner-approved after fix2."
CheckText "docs\smoke\v013-p1-s4-affected-map-check.md" "v013-p1-s4 maps affected files, routes, and docs"
CheckText "docs\progress\v013-p1-s4-evidence.md" "Affected static file: apps/master-system/web/routes/master/index.html."
CheckText "docs\progress\v013-p1-s4-evidence.md" "Affected static file Windows anchor: apps/master-system/web/routes/master/index.html."
CheckText "docs\progress\v013-p1-s4-evidence.md" "Scaffold build: not started."
CheckText "docs\acceptance-tests\v013-p1-s4.md" "Slice: v013-p1-s4 - Map affected files/routes/docs"
CheckText "docs\dev-prompts\v013-p1-s4.md" "Map Phase 1 affected files/routes/docs before any Phase 1 Dev Dashboard roadmap visibility scaffold build increment proceeds."
CheckPath "docs\ui\v013-p1-s4-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p1_s4_check.cmd"
CheckPath "scripts\master_system_v013_p1_s4_check.ps1"
CheckPath "Manifest json\v013-p1-s4-manifest.json"
CheckNotPath "v013-p1-s4-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p1_s3_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p1_complete_through": "v013-p1-s12"'
CheckJsonText "full-roadmap.json" '"v013_p1_s4_affected_files_routes_docs_mapped": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s4_affected_map_mode": "static-v013-p1-affected-files-routes-docs-map-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p1_s4_manifest": "Manifest json/v013-p1-s4-manifest.json"'
CheckJsonText "full-roadmap.json" '"affected_files_v013_p1_s4"'
CheckJsonText "full-roadmap.json" '"affected_routes_v013_p1_s4"'
CheckJsonText "full-roadmap.json" '"affected_docs_v013_p1_s4"'
CheckJsonText "full-roadmap.json" '"apps/master-system/web/routes/master/index.html"'
CheckJsonText "full-roadmap.json" '"/master direct-file static preview only"'
CheckJsonText "full-roadmap.json" '"scaffold_build_started": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'

Write-Host "Top-level v0.1 checker static inspection"
CheckText "scripts\master_system_v01_check.ps1" "Master System v0.1 foundation check"
CheckText "scripts\master_system_v01_check.ps1" '"current_slice": "v014-p1-s9"'
CheckText "scripts\master_system_v01_check.ps1" '"last_approved_slice": "v014-p1-s8"'
CheckText "scripts\master_system_v01_check.ps1" "RESULT: PASS"

Write-Host ""
Write-Host "Running top-level v0.1 foundation checker..."
$TopLevel = Join-Path $PSScriptRoot "master_system_v01_check.ps1"
& powershell -NoProfile -ExecutionPolicy Bypass -File $TopLevel
if ($LASTEXITCODE -ne 0) {
  Fail "top-level v0.1 foundation checker failed"
}



Write-Host ""
Write-Host "Checking v013-p1-s5 planned scaffold increment"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 1 planned scaffold increment"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p1-scaffold-increment"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p1-planned-scaffold-increment-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s4 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "Phase 1 roadmap status, evidence ledger, smoke check status, and owner approval gate stay text-only placeholders."
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p1-s5"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p1_s5_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s6 - Add visible/readable evidence"
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\ui\v013-p1-s5-master-home-scaffold-increment.md" "v013-p1-s5 - Phase 1 Planned Scaffold Increment Panel"
CheckText "docs\governance\v013-p1-s5-planned-scaffold-increment.md" "v013-p1-s5 Planned Scaffold Increment Boundary"
CheckText "docs\governance\v013-p1-s5-planned-scaffold-increment.md" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\reviews\v013-p1-s5-scaffold-increment-review.md" "v013-p1-s4 is recorded as owner-approved."
CheckText "docs\smoke\v013-p1-s5-scaffold-increment-check.md" "v013-p1-s5 adds a static/read-only Phase 1 scaffold increment"
CheckText "docs\progress\v013-p1-s5-evidence.md" "Planned scaffold increment: added."
CheckText "docs\progress\v013-p1-s5-evidence.md" "Dev Dashboard runtime: not built."
CheckText "docs\acceptance-tests\v013-p1-s5.md" "Slice: v013-p1-s5 - Add scaffold or planned build increment"
CheckText "docs\dev-prompts\v013-p1-s5.md" "Add the static/read-only Phase 1 scaffold or planned build increment"
CheckPath "docs\ui\v013-p1-s5-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p1_s5_check.cmd"
CheckPath "scripts\master_system_v013_p1_s5_check.ps1"
CheckPath "Manifest json\v013-p1-s5-manifest.json"
CheckNotPath "v013-p1-s5-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p1_s4_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p1_complete_through": "v013-p1-s12"'
CheckJsonText "full-roadmap.json" '"v013_p1_s5_scaffold_increment_added": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s5_scaffold_increment_mode": "static-v013-p1-planned-scaffold-increment-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p1_s5_manifest": "Manifest json/v013-p1-s5-manifest.json"'
CheckJsonText "full-roadmap.json" '"planned_scaffold_increment_added_v013_p1_s5": true'
CheckJsonText "full-roadmap.json" '"static_scaffold_increment_added_v013_p1_s5": true'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p1-s6 visible readable evidence"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 1 visible/readable evidence"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p1-visible-evidence"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p1-visible-readable-evidence-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s5 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p1-s6"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p1_s6_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Visible evidence ledger"
CheckText "apps\master-system\web\routes\master\index.html" "Readable proof chain"
CheckText "apps\master-system\web\routes\master\index.html" "Smoke evidence link"
CheckText "apps\master-system\web\routes\master\index.html" "Owner gate evidence"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s7 - Add fallback/error copy"
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\ui\v013-p1-s6-master-home-visible-readable-evidence.md" "v013-p1-s6 - Visible Readable Evidence Panel"
CheckText "docs\governance\v013-p1-s6-visible-readable-evidence.md" "v013-p1-s6 Visible Readable Evidence Boundary"
CheckText "docs\governance\v013-p1-s6-visible-readable-evidence.md" "No live evidence feed is added in this slice."
CheckText "docs\reviews\v013-p1-s6-visible-readable-evidence-review.md" "v013-p1-s5 is recorded as owner-approved."
CheckText "docs\smoke\v013-p1-s6-visible-readable-evidence-check.md" "v013-p1-s6 adds static visible/readable evidence"
CheckText "docs\progress\v013-p1-s6-evidence.md" "Visible evidence ledger: added."
CheckText "docs\progress\v013-p1-s6-evidence.md" "Live evidence feed: not built."
CheckText "docs\evidence\v013-p1-s6-visible-readable-evidence-ledger.md" "Visible Readable Evidence Ledger"
CheckText "docs\acceptance-tests\v013-p1-s6.md" "Slice: v013-p1-s6 - Add visible/readable evidence"
CheckText "docs\dev-prompts\v013-p1-s6.md" "Add static visible/readable evidence for the Phase 1 Dev Dashboard roadmap visibility scaffold after v013-p1-s5 owner approval."
CheckPath "docs\ui\v013-p1-s6-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p1_s6_check.cmd"
CheckPath "scripts\master_system_v013_p1_s6_check.ps1"
CheckPath "Manifest json\v013-p1-s6-manifest.json"
CheckNotPath "v013-p1-s6-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p1_s5_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p1_complete_through": "v013-p1-s12"'
CheckJsonText "full-roadmap.json" '"v013_p1_s6_visible_readable_evidence_added": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s6_visible_readable_evidence_mode": "static-v013-p1-visible-readable-evidence-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p1_s6_manifest": "Manifest json/v013-p1-s6-manifest.json"'
CheckJsonText "full-roadmap.json" '"visible_readable_evidence_added_v013_p1_s6": true'
CheckJsonText "full-roadmap.json" '"visible_evidence_ledger_added_v013_p1_s6": true'
CheckJsonText "full-roadmap.json" '"readable_proof_chain_added_v013_p1_s6": true'
CheckJsonText "full-roadmap.json" '"smoke_evidence_link_added_v013_p1_s6": true'
CheckJsonText "full-roadmap.json" '"owner_gate_evidence_added_v013_p1_s6": true'
CheckJsonText "full-roadmap.json" '"live_evidence_feed_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p1-s7 fallback/error copy"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 1 fallback/error copy"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p1-fallback-error-copy"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p1-fallback-error-copy-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s6 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p1-s7"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p1_s7_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Roadmap unavailable"
CheckText "apps\master-system\web\routes\master\index.html" "Evidence unavailable"
CheckText "apps\master-system\web\routes\master\index.html" "Smoke status unknown"
CheckText "apps\master-system\web\routes\master\index.html" "Action blocked"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s8 - Add smoke/acceptance checks"
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\ui\v013-p1-s7-master-home-fallback-error-copy.md" "v013-p1-s7 - Fallback Error Copy Panel"
CheckText "docs\governance\v013-p1-s7-fallback-error-copy.md" "v013-p1-s7 Fallback Error Copy Boundary"
CheckText "docs\governance\v013-p1-s7-fallback-error-copy.md" "No live retry behavior is added in this slice."
CheckText "docs\reviews\v013-p1-s7-fallback-error-copy-review.md" "v013-p1-s6 is recorded as owner-approved."
CheckText "docs\smoke\v013-p1-s7-fallback-error-copy-check.md" "v013-p1-s7 adds static fallback/error copy"
CheckText "docs\progress\v013-p1-s7-evidence.md" "Roadmap unavailable copy: added."
CheckText "docs\progress\v013-p1-s7-evidence.md" "Live retry behavior: not built."
CheckText "docs\evidence\v013-p1-s7-fallback-error-copy-ledger.md" "Fallback Error Copy Ledger"
CheckText "docs\acceptance-tests\v013-p1-s7.md" "Slice: v013-p1-s7 - Add fallback/error copy"
CheckText "docs\dev-prompts\v013-p1-s7.md" "Add static fallback/error copy for the Phase 1 Dev Dashboard roadmap visibility scaffold after v013-p1-s6 owner approval."
CheckPath "docs\ui\v013-p1-s7-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p1_s7_check.cmd"
CheckPath "scripts\master_system_v013_p1_s7_check.ps1"
CheckPath "Manifest json\v013-p1-s7-manifest.json"
CheckNotPath "v013-p1-s7-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p1_s6_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p1_complete_through": "v013-p1-s12"'
CheckJsonText "full-roadmap.json" '"v013_p1_s7_fallback_error_copy_added": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s7_fallback_error_copy_mode": "static-v013-p1-fallback-error-copy-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p1_s7_manifest": "Manifest json/v013-p1-s7-manifest.json"'
CheckJsonText "full-roadmap.json" '"fallback_error_copy_added_v013_p1_s7": true'
CheckJsonText "full-roadmap.json" '"roadmap_unavailable_copy_added_v013_p1_s7": true'
CheckJsonText "full-roadmap.json" '"evidence_unavailable_copy_added_v013_p1_s7": true'
CheckJsonText "full-roadmap.json" '"smoke_status_unknown_copy_added_v013_p1_s7": true'
CheckJsonText "full-roadmap.json" '"action_blocked_copy_added_v013_p1_s7": true'
CheckJsonText "full-roadmap.json" '"live_retry_behavior_built": false'
CheckJsonText "full-roadmap.json" '"reload_behavior_built": false'
CheckJsonText "full-roadmap.json" '"polling_behavior_built": false'
CheckJsonText "full-roadmap.json" '"runtime_error_handler_built": false'
CheckJsonText "full-roadmap.json" '"live_evidence_feed_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p1-s8 smoke/acceptance checks"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 1 smoke/acceptance checks"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p1-smoke-acceptance-checks"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p1-smoke-acceptance-checks-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s7 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p1-s8"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p1_s8_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Smoke check command"
CheckText "apps\master-system\web\routes\master\index.html" "Acceptance checklist"
CheckText "apps\master-system\web\routes\master\index.html" "RESULT: PASS"
CheckText "apps\master-system\web\routes\master\index.html" "Passing checks alone does not approve this slice"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s9 - Fix any FAIL results"
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\ui\v013-p1-s8-master-home-smoke-acceptance-checks.md" "v013-p1-s8 - Phase 1 Smoke Acceptance Checks Panel"
CheckText "docs\governance\v013-p1-s8-smoke-acceptance-checks.md" "v013-p1-s8 Smoke Acceptance Checks Boundary"
CheckText "docs\governance\v013-p1-s8-smoke-acceptance-checks.md" "No UI-triggered check runner is built in this slice."
CheckText "docs\reviews\v013-p1-s8-smoke-acceptance-checks-review.md" "v013-p1-s7 is recorded as owner-approved."
CheckText "docs\smoke\v013-p1-s8-smoke-acceptance-checks.md" "v013-p1-s8 adds static Phase 1 smoke/acceptance checks visibility."
CheckText "docs\progress\v013-p1-s8-evidence.md" "Smoke check command visible: added."
CheckText "docs\progress\v013-p1-s8-evidence.md" "Acceptance automation: not built."
CheckText "docs\evidence\v013-p1-s8-smoke-acceptance-ledger.md" "Smoke Acceptance Ledger"
CheckText "docs\acceptance-tests\v013-p1-s8.md" "Slice: v013-p1-s8 - Add smoke/acceptance checks"
CheckText "docs\dev-prompts\v013-p1-s8.md" "Add static Phase 1 smoke/acceptance checks for the Dev Dashboard roadmap visibility scaffold after v013-p1-s7 owner approval."
CheckPath "docs\ui\v013-p1-s8-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p1_s8_check.cmd"
CheckPath "scripts\master_system_v013_p1_s8_check.ps1"
CheckPath "Manifest json\v013-p1-s8-manifest.json"
CheckNotPath "v013-p1-s8-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p1_s7_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p1_complete_through": "v013-p1-s12"'
CheckJsonText "full-roadmap.json" '"v013_p1_s8_smoke_acceptance_checks_added": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s8_smoke_acceptance_checks_mode": "static-v013-p1-smoke-acceptance-checks-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p1_s8_manifest": "Manifest json/v013-p1-s8-manifest.json"'
CheckJsonText "full-roadmap.json" '"smoke_acceptance_checks_added_v013_p1_s8": true'
CheckJsonText "full-roadmap.json" '"smoke_check_command_visible_v013_p1_s8": true'
CheckJsonText "full-roadmap.json" '"acceptance_checklist_visible_v013_p1_s8": true'
CheckJsonText "full-roadmap.json" '"expected_result_copy_visible_v013_p1_s8": true'
CheckJsonText "full-roadmap.json" '"owner_approval_rule_visible_v013_p1_s8": true'
CheckJsonText "full-roadmap.json" '"ui_triggered_check_runner_built": false'
CheckJsonText "full-roadmap.json" '"acceptance_automation_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p1-s9 FAIL-results review"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 1 FAIL-results review"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p1-fail-results-review"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p1-fail-results-review-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s8 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p1-s9"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p1_s9_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "No blocking FAIL results are carried forward."
CheckText "apps\master-system\web\routes\master\index.html" "Previous checker fixes remain carried forward"
CheckText "apps\master-system\web\routes\master\index.html" "Live FAIL scanner: not built."
CheckText "apps\master-system\web\routes\master\index.html" "Automatic fix runner: not built."
CheckText "apps\master-system\web\routes\master\index.html" "UI-triggered checker: not built."
CheckText "apps\master-system\web\routes\master\index.html" "Acceptance automation: not built."
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s10 - Add rollback/rescue notes"
CheckText "docs\ui\v013-p1-s9-master-home-fail-results-review.md" "v013-p1-s9 - Phase 1 FAIL Results Review Panel"
CheckText "docs\governance\v013-p1-s9-fail-results-review.md" "v013-p1-s9 FAIL Results Review Boundary"
CheckText "docs\governance\v013-p1-s9-fail-results-review.md" "No live FAIL scanner is built in this slice."
CheckText "docs\reviews\v013-p1-s9-fail-results-review.md" "v013-p1-s8 is recorded as owner-approved."
CheckText "docs\smoke\v013-p1-s9-fail-results-review-check.md" "v013-p1-s9 records static FAIL-results review handling."
CheckText "docs\progress\v013-p1-s9-evidence.md" "No blocking FAIL results are carried forward."
CheckText "docs\progress\v013-p1-s9-evidence.md" "Stop-on-FAIL rule visible: added."
CheckText "docs\evidence\v013-p1-s9-fail-results-ledger.md" "FAIL Results Ledger"
CheckText "docs\acceptance-tests\v013-p1-s9.md" "Slice: v013-p1-s9 - Fix any FAIL results"
CheckText "docs\dev-prompts\v013-p1-s9.md" "Add static Phase 1 FAIL-results review copy for the Dev Dashboard roadmap visibility scaffold after v013-p1-s8 owner approval."
CheckPath "docs\ui\v013-p1-s9-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p1_s9_check.cmd"
CheckPath "scripts\master_system_v013_p1_s9_check.ps1"
CheckPath "Manifest json\v013-p1-s9-manifest.json"
CheckNotPath "v013-p1-s9-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p1_s8_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p1_complete_through": "v013-p1-s12"'
CheckJsonText "full-roadmap.json" '"v013_p1_s9_fail_results_review_added": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s9_fail_results_review_mode": "static-v013-p1-fail-results-review-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p1_s9_manifest": "Manifest json/v013-p1-s9-manifest.json"'
CheckJsonText "full-roadmap.json" '"fail_results_review_added_v013_p1_s9": true'
CheckJsonText "full-roadmap.json" '"no_blocking_fail_results_carried_forward_v013_p1_s9": true'
CheckJsonText "full-roadmap.json" '"stop_on_fail_rule_visible_v013_p1_s9": true'
CheckJsonText "full-roadmap.json" '"previous_checker_fixes_carried_forward_v013_p1_s9"'
CheckJsonText "full-roadmap.json" '"live_fail_scanner_built": false'
CheckJsonText "full-roadmap.json" '"automatic_fix_runner_built": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_check_runner_built": false'
CheckJsonText "full-roadmap.json" '"acceptance_automation_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p1-s10 rollback/rescue notes"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 1 rollback/rescue notes"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p1-rollback-rescue-notes"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p1-rollback-rescue-notes-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s9 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p1-s10"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p1_s10_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Restore the previous static file snapshot only by manual owner action."
CheckText "apps\master-system\web\routes\master\index.html" "No rollback script is executed."
CheckText "apps\master-system\web\routes\master\index.html" "No automatic rollback is built."
CheckText "apps\master-system\web\routes\master\index.html" "No UI file overwrite is built."
CheckText "apps\master-system\web\routes\master\index.html" "No live rescue runner is built."
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s11 - Update roadmap/manifests"
CheckText "docs\ui\v013-p1-s10-master-home-rollback-rescue-notes.md" "v013-p1-s10 - Phase 1 Rollback Rescue Notes Panel"
CheckText "docs\rollback\v013-p1-s10-rollback-rescue-notes.md" "Manual Rescue Path"
CheckText "docs\rollback\v013-p1-s10-rollback-rescue-notes.md" "No rollback script is executed."
CheckText "docs\rollback\v013-p1-s10-rollback-rescue-notes.md" "No automatic rollback is built."
CheckText "docs\rollback\v013-p1-s10-rollback-rescue-notes.md" "No UI file overwrite is built."
CheckText "docs\reviews\v013-p1-s10-rollback-rescue-notes-review.md" "v013-p1-s9 is recorded as owner-approved."
CheckText "docs\smoke\v013-p1-s10-rollback-rescue-notes-check.md" "v013-p1-s10 records static rollback/rescue notes."
CheckText "docs\progress\v013-p1-s10-evidence.md" "Rollback/rescue notes panel: added."
CheckText "docs\progress\v013-p1-s10-evidence.md" "Previous static index snapshot: recorded."
CheckText "docs\evidence\v013-p1-s10-rollback-rescue-ledger.md" "Rollback Rescue Ledger"
CheckText "docs\acceptance-tests\v013-p1-s10.md" "Slice: v013-p1-s10 - Add rollback/rescue notes"
CheckText "docs\dev-prompts\v013-p1-s10.md" "Add static Phase 1 rollback/rescue notes for the Dev Dashboard roadmap visibility scaffold after v013-p1-s9 owner approval."
CheckPath "docs\ui\v013-p1-s10-master-home-previous-index-snapshot.html.txt"
CheckPath "scripts\master_system_v013_p1_s10_check.cmd"
CheckPath "scripts\master_system_v013_p1_s10_check.ps1"
CheckPath "Manifest json\v013-p1-s10-manifest.json"
CheckNotPath "v013-p1-s10-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p1_s9_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p1_complete_through": "v013-p1-s12"'
CheckJsonText "full-roadmap.json" '"v013_p1_s10_rollback_rescue_notes_added": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s10_rollback_rescue_notes_mode": "static-v013-p1-rollback-rescue-notes-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p1_s10_manifest": "Manifest json/v013-p1-s10-manifest.json"'
CheckJsonText "full-roadmap.json" '"rollback_rescue_notes_added_v013_p1_s10": true'
CheckJsonText "full-roadmap.json" '"previous_static_index_snapshot_recorded_v013_p1_s10": true'
CheckJsonText "full-roadmap.json" '"manual_rescue_path_documented_v013_p1_s10": true'
CheckJsonText "full-roadmap.json" '"previous_checker_rerun_instruction_visible_v013_p1_s10": true'
CheckJsonText "full-roadmap.json" '"current_checker_command_visible_v013_p1_s10": true'
CheckJsonText "full-roadmap.json" '"rollback_script_executed": false'
CheckJsonText "full-roadmap.json" '"automatic_rollback_built": false'
CheckJsonText "full-roadmap.json" '"live_rescue_runner_built": false'
CheckJsonText "full-roadmap.json" '"ui_file_overwrite_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p1-s11 roadmap/manifest update"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 1 roadmap/manifest update"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p1-roadmap-manifest-update"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p1-roadmap-manifest-update-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s10 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s11 updates roadmap/manifests for static review."
CheckText "apps\master-system\web\routes\master\index.html" "Manifest json/v013-p1-s11-manifest.json records the slice package."
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p1_s11_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p1-s11"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s12 - Owner approval gate"
CheckText "docs\ui\v013-p1-s11-master-home-roadmap-manifest-update.md" "v013-p1-s11 - Phase 1 Roadmap Manifest Update Panel"
CheckText "docs\roadmap\v013-p1-s11-roadmap-manifest-update.md" "Current review slice: v013-p1-s11"
CheckText "docs\roadmap\v013-p1-s11-roadmap-manifest-update.md" "No root-level slice manifest is added."
CheckText "docs\evidence\v013-p1-s11-roadmap-manifest-ledger.md" "Roadmap Manifest Ledger"
CheckText "docs\reviews\v013-p1-s11-roadmap-manifest-update-review.md" "v013-p1-s10 is recorded as owner-approved."
CheckText "docs\smoke\v013-p1-s11-roadmap-manifest-update-check.md" "v013-p1-s11 updates roadmap/manifests"
CheckText "docs\progress\v013-p1-s11-evidence.md" "Roadmap/manifest update panel: added."
CheckText "docs\progress\v013-p1-s11-evidence.md" "Root-level slice manifest: not added."
CheckText "docs\acceptance-tests\v013-p1-s11.md" "Slice: v013-p1-s11 - Update roadmap/manifests"
CheckText "docs\dev-prompts\v013-p1-s11.md" "Add static Phase 1 roadmap/manifest update visibility"
CheckPath "docs\ui\v013-p1-s11-master-home-previous-index-snapshot.html.txt"
CheckPath "docs\patches\v013-p1-s11-patch-readme.md"
CheckPath "scripts\master_system_v013_p1_s11_check.cmd"
CheckPath "scripts\master_system_v013_p1_s11_check.ps1"
CheckPath "Manifest json\v013-p1-s11-manifest.json"
CheckNotPath "v013-p1-s11-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p1_s10_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p1_complete_through": "v013-p1-s12"'
CheckJsonText "full-roadmap.json" '"v013_p1_s11_roadmap_manifest_update_added": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s11_roadmap_manifest_update_mode": "static-v013-p1-roadmap-manifest-update-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p1_s11_manifest": "Manifest json/v013-p1-s11-manifest.json"'
CheckJsonText "full-roadmap.json" '"roadmap_manifest_update_added_v013_p1_s11": true'
CheckJsonText "full-roadmap.json" '"roadmap_json_updated_v013_p1_s11": true'
CheckJsonText "full-roadmap.json" '"roadmap_md_updated_v013_p1_s11": true'
CheckJsonText "full-roadmap.json" '"readme_current_state_updated_v013_p1_s11": true'
CheckJsonText "full-roadmap.json" '"slice_manifest_added_v013_p1_s11": true'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p1_s11": false'
CheckJsonText "full-roadmap.json" '"smoke_checker_aligned_v013_p1_s11": true'
CheckJsonText "full-roadmap.json" '"v01_checker_aligned_v013_p1_s11": true'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_router_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p1-s12 owner approval gate"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 1 owner approval gate"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p1-owner-approval-gate"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p1-owner-approval-gate-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s11 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s12 is the Phase 1 owner approval gate."
CheckText "apps\master-system\web\routes\master\index.html" "APPROVED: v013-p1-s12"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p1_s12_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Passing checks alone does not approve this gate."
CheckText "apps\master-system\web\routes\master\index.html" "AI must not approve this gate."
CheckText "apps\master-system\web\routes\master\index.html" "Checker scripts must not approve this gate."
CheckText "apps\master-system\web\routes\master\index.html" "The next phase does not begin automatically."
CheckText "apps\master-system\web\routes\master\index.html" "Thor approval is required before beginning v013-p2-s1."
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime is built in this slice."
CheckText "docs\ui\v013-p1-s12-master-home-owner-approval-gate.md" "v013-p1-s12 - Phase 1 Owner Approval Gate Panel"
CheckText "docs\governance\v013-p1-s12-owner-approval-gate.md" "v013-p1-s12 Owner Approval Gate"
CheckText "docs\governance\v013-p1-s12-owner-approval-gate.md" "APPROVED: v013-p1-s12"
CheckText "docs\governance\v013-p1-s12-owner-approval-gate.md" "Passing checks alone does not approve this gate."
CheckText "docs\governance\v013-p1-s12-owner-approval-gate.md" "AI must not approve this gate."
CheckText "docs\governance\v013-p1-s12-owner-approval-gate.md" "Checker scripts must not approve this gate."
CheckText "docs\governance\v013-p1-s12-owner-approval-gate.md" "The next phase does not begin automatically."
CheckText "docs\governance\v013-p1-s12-owner-approval-gate.md" "Thor approval is required before beginning v013-p2-s1."
CheckText "docs\reviews\v013-p1-s12-owner-approval-gate-review.md" "v013-p1-s11 is recorded as owner-approved."
CheckText "docs\smoke\v013-p1-s12-owner-approval-gate-check.md" "v013-p1-s12 adds static owner approval gate visibility"
CheckText "docs\progress\v013-p1-s12-evidence.md" "Owner approval gate panel: added."
CheckText "docs\progress\v013-p1-s12-evidence.md" "Next phase: not started."
CheckText "docs\evidence\v013-p1-s12-owner-approval-ledger.md" "Owner Approval Ledger"
CheckText "docs\acceptance-tests\v013-p1-s12.md" "Slice: v013-p1-s12 - Owner approval gate"
CheckText "docs\dev-prompts\v013-p1-s12.md" "Add static Phase 1 owner approval gate visibility"
CheckPath "docs\ui\v013-p1-s12-master-home-previous-index-snapshot.html.txt"
CheckPath "docs\patches\v013-p1-s12-patch-readme.md"
CheckPath "scripts\master_system_v013_p1_s12_check.cmd"
CheckPath "scripts\master_system_v013_p1_s12_check.ps1"
CheckPath "Manifest json\v013-p1-s12-manifest.json"
CheckNotPath "v013-p1-s12-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p1_s11_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p1_complete_through": "v013-p1-s12"'
CheckJsonText "full-roadmap.json" '"v013_p1_s12_owner_approval_gate_added": true'
CheckJsonText "full-roadmap.json" '"v013_p1_s12_owner_approval_gate_mode": "static-v013-p1-owner-approval-gate-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p1_s12_manifest": "Manifest json/v013-p1-s12-manifest.json"'
CheckJsonText "full-roadmap.json" '"owner_approval_gate_added_v013_p1_s12": true'
CheckJsonText "full-roadmap.json" '"owner_approval_gate_visible_v013_p1_s12": true'
CheckJsonText "full-roadmap.json" '"owner_approval_phrase_visible_v013_p1_s12": true'
CheckJsonText "full-roadmap.json" '"passing_checks_approval_disabled": true'
CheckJsonText "full-roadmap.json" '"ai_approval_disabled": true'
CheckJsonText "full-roadmap.json" '"checker_script_approval_disabled": true'
CheckJsonText "full-roadmap.json" '"next_phase_started": false'
CheckJsonText "full-roadmap.json" '"v013_p2_started": true'
CheckJsonText "full-roadmap.json" '"slice_manifest_added_v013_p1_s12": true'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p1_s12": false'
CheckJsonText "full-roadmap.json" '"smoke_checker_aligned_v013_p1_s12": true'
CheckJsonText "full-roadmap.json" '"v01_checker_aligned_v013_p1_s12": true'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_router_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p2-s1 required checks list"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 2 required checks list"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p2-required-checks"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p2-required-checks-list-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p1-s12 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s1 lists the required checks for Phase 2 review."
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p2_s1_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Required check: docs existence checks."
CheckText "apps\master-system\web\routes\master\index.html" "Required check: route/file existence checks."
CheckText "apps\master-system\web\routes\master\index.html" "Required check: required text checks."
CheckText "apps\master-system\web\routes\master\index.html" "Required check: JSON validity checks."
CheckText "apps\master-system\web\routes\master\index.html" "Required check: smoke command visibility checks."
CheckText "apps\master-system\web\routes\master\index.html" "Required check: evidence log checks."
CheckText "apps\master-system\web\routes\master\index.html" "Required check: owner evidence review gate checks."
CheckText "apps\master-system\web\routes\master\index.html" "No Dev Dashboard runtime, live checker runner, or automation is built in this slice."
CheckText "docs\ui\v013-p2-s1-master-home-required-checks.md" "v013-p2-s1 - Phase 2 Required Checks List Panel"
CheckText "docs\checks\v013-p2-s1-required-checks-list.md" "v013-p2-s1 Required Checks List"
CheckText "docs\checks\v013-p2-s1-required-checks-list.md" "Docs existence checks."
CheckText "docs\checks\v013-p2-s1-required-checks-list.md" "Route/file existence checks."
CheckText "docs\checks\v013-p2-s1-required-checks-list.md" "JSON validity checks."
CheckText "docs\reviews\v013-p2-s1-required-checks-review.md" "v013-p1-s12 is recorded as owner-approved."
CheckText "docs\smoke\v013-p2-s1-required-checks-check.md" "v013-p2-s1 lists the required Phase 2 checks."
CheckText "docs\progress\v013-p2-s1-evidence.md" "Required checks list panel: added."
CheckText "docs\progress\v013-p2-s1-evidence.md" "Live checker runner: not built."
CheckText "docs\acceptance-tests\v013-p2-s1.md" "Slice: v013-p2-s1 - List required checks"
CheckText "docs\dev-prompts\v013-p2-s1.md" "List required Phase 2 checks for the static Dev Dashboard roadmap visibility scaffold after v013-p1-s12 owner approval."
CheckPath "docs\ui\v013-p2-s1-master-home-previous-index-snapshot.html.txt"
CheckPath "docs\patches\v013-p2-s1-patch-readme.md"
CheckPath "scripts\master_system_v013_p2_s1_check.cmd"
CheckPath "scripts\master_system_v013_p2_s1_check.ps1"
CheckPath "Manifest json\v013-p2-s1-manifest.json"
CheckNotPath "v013-p2-s1-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p1_s12_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p1_owner_gate_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p1_complete_through": "v013-p1-s12"'
CheckJsonText "full-roadmap.json" '"v013_p2_started": true'
CheckJsonText "full-roadmap.json" '"v013_p2_started_by_owner_after_p1_gate": true'
CheckJsonText "full-roadmap.json" '"v013_p2_planning_track_active": true'
CheckJsonText "full-roadmap.json" '"v013_p2_s1_required_checks_listed": true'
CheckJsonText "full-roadmap.json" '"v013_p2_s1_required_checks_mode": "static-v013-p2-required-checks-list-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p2_s1_manifest": "Manifest json/v013-p2-s1-manifest.json"'
CheckJsonText "full-roadmap.json" '"required_checks_listed_v013_p2_s1": true'
CheckJsonText "full-roadmap.json" '"docs_existence_checks_required_v013_p2_s1": true'
CheckJsonText "full-roadmap.json" '"route_file_existence_checks_required_v013_p2_s1": true'
CheckJsonText "full-roadmap.json" '"required_text_checks_required_v013_p2_s1": true'
CheckJsonText "full-roadmap.json" '"json_validity_checks_required_v013_p2_s1": true'
CheckJsonText "full-roadmap.json" '"smoke_command_visibility_checks_required_v013_p2_s1": true'
CheckJsonText "full-roadmap.json" '"evidence_log_checks_required_v013_p2_s1": true'
CheckJsonText "full-roadmap.json" '"owner_evidence_review_gate_checks_required_v013_p2_s1": true'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_check_runner_built": false'
CheckJsonText "full-roadmap.json" '"acceptance_automation_built": false'
CheckJsonText "full-roadmap.json" '"slice_manifest_added_v013_p2_s1": true'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p2_s1": false'
CheckJsonText "full-roadmap.json" '"smoke_checker_aligned_v013_p2_s1": true'
CheckJsonText "full-roadmap.json" '"v01_checker_aligned_v013_p2_s1": true'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_router_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p2-s2 docs existence checks"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 2 docs existence checks"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p2-docs-existence"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p2-docs-existence-checks-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s1 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s2 adds docs existence checks for Phase 2 review."
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p2_s2_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Docs existence check: docs/checks/v013-p2-s1-required-checks-list.md exists."
CheckText "apps\master-system\web\routes\master\index.html" "Docs existence check: docs/checks/v013-p2-s2-docs-existence-checks.md exists."
CheckText "apps\master-system\web\routes\master\index.html" "Docs existence check: docs/reviews/v013-p2-s2-docs-existence-review.md exists."
CheckText "apps\master-system\web\routes\master\index.html" "Docs existence check: docs/smoke/v013-p2-s2-docs-existence-check.md exists."
CheckText "apps\master-system\web\routes\master\index.html" "No live checker runner, UI-triggered checker, or automation is built in this slice."
CheckText "docs\ui\v013-p2-s2-master-home-docs-existence-checks.md" "v013-p2-s2 - Phase 2 Docs Existence Checks Panel"
CheckText "docs\checks\v013-p2-s2-docs-existence-checks.md" "v013-p2-s2 Docs Existence Checks"
CheckText "docs\checks\v013-p2-s2-docs-existence-checks.md" "Docs Existence Checks Added"
CheckText "docs\checks\v013-p2-s2-docs-existence-checks.md" "docs/checks/v013-p2-s1-required-checks-list.md"
CheckText "docs\checks\v013-p2-s2-docs-existence-checks.md" "Manifest json/v013-p2-s2-manifest.json"
CheckText "docs\reviews\v013-p2-s2-docs-existence-review.md" "v013-p2-s1 is recorded as owner-approved."
CheckText "docs\smoke\v013-p2-s2-docs-existence-check.md" "v013-p2-s2 adds docs existence checks."
CheckText "docs\progress\v013-p2-s2-evidence.md" "Docs existence checks panel: added."
CheckText "docs\progress\v013-p2-s2-evidence.md" "Live checker runner: not built."
CheckText "docs\acceptance-tests\v013-p2-s2.md" "Slice: v013-p2-s2 - Add docs existence checks"
CheckText "docs\dev-prompts\v013-p2-s2.md" "Add docs existence checks for the static Phase 2 evidence and smoke-check track after v013-p2-s1 owner approval."
CheckPath "docs\ui\v013-p2-s2-master-home-previous-index-snapshot.html.txt"
CheckPath "docs\patches\v013-p2-s2-patch-readme.md"
CheckPath "scripts\master_system_v013_p2_s2_check.cmd"
CheckPath "scripts\master_system_v013_p2_s2_check.ps1"
CheckPath "Manifest json\v013-p2-s2-manifest.json"
CheckNotPath "v013-p2-s2-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p2_s1_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p2_complete_through": "v013-p2-s9"'
CheckJsonText "full-roadmap.json" '"v013_p2_s2_docs_existence_checks_added": true'
CheckJsonText "full-roadmap.json" '"v013_p2_s2_docs_existence_checks_mode": "static-v013-p2-docs-existence-checks-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p2_s2_manifest": "Manifest json/v013-p2-s2-manifest.json"'
CheckJsonText "full-roadmap.json" '"docs_existence_checks_added_v013_p2_s2": true'
CheckJsonText "full-roadmap.json" '"docs_existence_checks_panel_visible_v013_p2_s2": true'
CheckJsonText "full-roadmap.json" '"docs_existence_checks_document_added_v013_p2_s2": true'
CheckJsonText "full-roadmap.json" '"docs_existence_check_paths_visible_v013_p2_s2": true'
CheckJsonText "full-roadmap.json" '"slice_manifest_added_v013_p2_s2": true'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p2_s2": false'
CheckJsonText "full-roadmap.json" '"smoke_checker_aligned_v013_p2_s2": true'
CheckJsonText "full-roadmap.json" '"v01_checker_aligned_v013_p2_s2": true'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_check_runner_built": false'
CheckJsonText "full-roadmap.json" '"acceptance_automation_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_router_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p2-s3 route/file existence checks"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 2 route/file existence checks"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p2-route-file-existence"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p2-route-file-existence-checks-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s2 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s3 adds route/file existence checks for Phase 2 review."
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p2_s3_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Route/file existence check: apps/master-system/web/routes/master/index.html exists."
CheckText "apps\master-system\web\routes\master\index.html" "Route/file existence check: docs/ui/v013-p2-s3-master-home-route-file-existence-checks.md exists."
CheckText "apps\master-system\web\routes\master\index.html" "Route/file existence check: docs/checks/v013-p2-s3-route-file-existence-checks.md exists."
CheckText "apps\master-system\web\routes\master\index.html" "Route/file existence check: scripts/master_system_v013_p2_s3_check.cmd exists."
CheckText "apps\master-system\web\routes\master\index.html" "Route/file existence check: scripts/master_system_v013_p2_s3_check.ps1 exists."
CheckText "apps\master-system\web\routes\master\index.html" "Route/file existence check: Manifest json/v013-p2-s3-manifest.json exists."
CheckText "apps\master-system\web\routes\master\index.html" "Direct-file static route only: no localhost route is created."
CheckText "apps\master-system\web\routes\master\index.html" "No localhost route, runtime router, live checker runner, UI-triggered checker, or automation is built in this slice."
CheckText "docs\ui\v013-p2-s3-master-home-route-file-existence-checks.md" "v013-p2-s3 - Phase 2 Route/File Existence Checks Panel"
CheckText "docs\checks\v013-p2-s3-route-file-existence-checks.md" "v013-p2-s3 Route/File Existence Checks"
CheckText "docs\checks\v013-p2-s3-route-file-existence-checks.md" "Route/File Existence Checks Added"
CheckText "docs\checks\v013-p2-s3-route-file-existence-checks.md" "apps/master-system/web/routes/master/index.html"
CheckText "docs\checks\v013-p2-s3-route-file-existence-checks.md" "Manifest json/v013-p2-s3-manifest.json"
CheckText "docs\reviews\v013-p2-s3-route-file-existence-review.md" "v013-p2-s2 is recorded as owner-approved."
CheckText "docs\smoke\v013-p2-s3-route-file-existence-check.md" "v013-p2-s3 adds route/file existence checks."
CheckText "docs\progress\v013-p2-s3-evidence.md" "Route/file existence checks panel: added."
CheckText "docs\progress\v013-p2-s3-evidence.md" "Static route file checked: apps/master-system/web/routes/master/index.html."
CheckText "docs\progress\v013-p2-s3-evidence.md" "Live checker runner: not built."
CheckText "docs\acceptance-tests\v013-p2-s3.md" "Slice: v013-p2-s3 - Add route/file existence checks"
CheckText "docs\dev-prompts\v013-p2-s3.md" "Add route/file existence checks for the static Phase 2 evidence and smoke-check track after v013-p2-s2 owner approval."
CheckPath "apps\master-system\web\routes\master\index.html"
CheckPath "docs\ui\v013-p2-s3-master-home-previous-index-snapshot.html.txt"
CheckPath "docs\patches\v013-p2-s3-patch-readme.md"
CheckPath "scripts\master_system_v013_p2_s3_check.cmd"
CheckPath "scripts\master_system_v013_p2_s3_check.ps1"
CheckPath "Manifest json\v013-p2-s3-manifest.json"
CheckNotPath "v013-p2-s3-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p2_s2_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p2_complete_through": "v013-p2-s9"'
CheckJsonText "full-roadmap.json" '"v013_p2_s3_route_file_existence_checks_added": true'
CheckJsonText "full-roadmap.json" '"v013_p2_s3_route_file_existence_checks_mode": "static-v013-p2-route-file-existence-checks-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p2_s3_manifest": "Manifest json/v013-p2-s3-manifest.json"'
CheckJsonText "full-roadmap.json" '"route_file_existence_checks_added_v013_p2_s3": true'
CheckJsonText "full-roadmap.json" '"route_file_existence_checks_panel_visible_v013_p2_s3": true'
CheckJsonText "full-roadmap.json" '"route_file_existence_checks_document_added_v013_p2_s3": true'
CheckJsonText "full-roadmap.json" '"route_file_existence_check_paths_visible_v013_p2_s3": true'
CheckJsonText "full-roadmap.json" '"slice_manifest_added_v013_p2_s3": true'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p2_s3": false'
CheckJsonText "full-roadmap.json" '"smoke_checker_aligned_v013_p2_s3": true'
CheckJsonText "full-roadmap.json" '"v01_checker_aligned_v013_p2_s3": true'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_check_runner_built": false'
CheckJsonText "full-roadmap.json" '"acceptance_automation_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_router_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p2-s4 required text checks"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 2 required text checks"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p2-required-text"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p2-required-text-checks-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s3 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s4 adds required text checks for Phase 2 review."
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p2_s4_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Required text check: MY EYES ONLY."
CheckText "apps\master-system\web\routes\master\index.html" "Required text check: Static / Read-only / No live data."
CheckText "apps\master-system\web\routes\master\index.html" "Required text check: No Dev Dashboard runtime."
CheckText "apps\master-system\web\routes\master\index.html" "Required text check: No localhost route is created."
CheckText "apps\master-system\web\routes\master\index.html" "Required text check: Passing checks alone does not approve this slice."
CheckText "apps\master-system\web\routes\master\index.html" "Required text check: Stop on RESULT: FAIL and make a reviewed fix patch before moving forward."
CheckText "apps\master-system\web\routes\master\index.html" "No live checker runner, UI-triggered checker, runtime route, API route, or automation is built in this slice."
CheckText "docs\ui\v013-p2-s4-master-home-required-text-checks.md" "v013-p2-s4 - Phase 2 Required Text Checks Panel"
CheckText "docs\checks\v013-p2-s4-required-text-checks.md" "v013-p2-s4 Required Text Checks"
CheckText "docs\checks\v013-p2-s4-required-text-checks.md" "Required Text Checks Added"
CheckText "docs\checks\v013-p2-s4-required-text-checks.md" "MY EYES ONLY"
CheckText "docs\checks\v013-p2-s4-required-text-checks.md" "Manifest json/v013-p2-s4-manifest.json"
CheckText "docs\reviews\v013-p2-s4-required-text-review.md" "v013-p2-s3 is recorded as owner-approved."
CheckText "docs\smoke\v013-p2-s4-required-text-check.md" "v013-p2-s4 adds required text checks."
CheckText "docs\progress\v013-p2-s4-evidence.md" "Required text checks panel: added."
CheckText "docs\progress\v013-p2-s4-evidence.md" "Live checker runner: not built."
CheckText "docs\acceptance-tests\v013-p2-s4.md" "Slice: v013-p2-s4 - Add required text checks"
CheckText "docs\dev-prompts\v013-p2-s4.md" "Add required text checks for the static Phase 2 evidence and smoke-check track after v013-p2-s3 owner approval."
CheckPath "docs\ui\v013-p2-s4-master-home-previous-index-snapshot.html.txt"
CheckPath "docs\patches\v013-p2-s4-patch-readme.md"
CheckPath "scripts\master_system_v013_p2_s4_check.cmd"
CheckPath "scripts\master_system_v013_p2_s4_check.ps1"
CheckPath "Manifest json\v013-p2-s4-manifest.json"
CheckNotPath "v013-p2-s4-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p2_s3_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p2_complete_through": "v013-p2-s9"'
CheckJsonText "full-roadmap.json" '"v013_p2_s4_required_text_checks_added": true'
CheckJsonText "full-roadmap.json" '"v013_p2_s4_required_text_checks_mode": "static-v013-p2-required-text-checks-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p2_s4_manifest": "Manifest json/v013-p2-s4-manifest.json"'
CheckJsonText "full-roadmap.json" '"required_text_checks_added_v013_p2_s4": true'
CheckJsonText "full-roadmap.json" '"required_text_checks_panel_visible_v013_p2_s4": true'
CheckJsonText "full-roadmap.json" '"required_text_checks_document_added_v013_p2_s4": true'
CheckJsonText "full-roadmap.json" '"required_text_check_anchors_visible_v013_p2_s4": true'
CheckJsonText "full-roadmap.json" '"slice_manifest_added_v013_p2_s4": true'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p2_s4": false'
CheckJsonText "full-roadmap.json" '"smoke_checker_aligned_v013_p2_s4": true'
CheckJsonText "full-roadmap.json" '"v01_checker_aligned_v013_p2_s4": true'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_check_runner_built": false'
CheckJsonText "full-roadmap.json" '"acceptance_automation_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_router_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p2-s5 JSON validity checks"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 2 JSON validity checks"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p2-json-validity"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p2-json-validity-checks-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s4 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s5 adds JSON validity checks for Phase 2 review."
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p2_s5_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "JSON validity check: full-roadmap.json parses as JSON."
CheckText "apps\master-system\web\routes\master\index.html" "JSON validity check: Manifest json/v013-p2-s1-manifest.json parses as JSON."
CheckText "apps\master-system\web\routes\master\index.html" "JSON validity check: Manifest json/v013-p2-s5-manifest.json parses as JSON."
CheckText "apps\master-system\web\routes\master\index.html" "No live checker runner, UI-triggered checker, runtime route, API route, or automation is built in this slice."
CheckText "docs\ui\v013-p2-s5-master-home-json-validity-checks.md" "v013-p2-s5 - Phase 2 JSON Validity Checks Panel"
CheckText "docs\checks\v013-p2-s5-json-validity-checks.md" "v013-p2-s5 JSON Validity Checks"
CheckText "docs\checks\v013-p2-s5-json-validity-checks.md" "JSON Validity Checks Added"
CheckText "docs\checks\v013-p2-s5-json-validity-checks.md" "full-roadmap.json"
CheckText "docs\checks\v013-p2-s5-json-validity-checks.md" "Manifest json/v013-p2-s5-manifest.json"
CheckText "docs\reviews\v013-p2-s5-json-validity-review.md" "v013-p2-s4 is recorded as owner-approved."
CheckText "docs\smoke\v013-p2-s5-json-validity-check.md" "v013-p2-s5 adds JSON validity checks."
CheckText "docs\progress\v013-p2-s5-evidence.md" "JSON validity checks panel: added."
CheckText "docs\progress\v013-p2-s5-evidence.md" "Static JSON parse checks added to repository checkers."
CheckText "docs\progress\v013-p2-s5-evidence.md" "Live checker runner: not built."
CheckText "docs\acceptance-tests\v013-p2-s5.md" "Slice: v013-p2-s5 - Add JSON validity checks"
CheckText "docs\dev-prompts\v013-p2-s5.md" "Add JSON validity checks for the static Phase 2 evidence and smoke-check track after v013-p2-s4 owner approval."
CheckPath "docs\ui\v013-p2-s5-master-home-previous-index-snapshot.html.txt"
CheckPath "docs\patches\v013-p2-s5-patch-readme.md"
CheckPath "scripts\master_system_v013_p2_s5_check.cmd"
CheckPath "scripts\master_system_v013_p2_s5_check.ps1"
CheckPath "Manifest json\v013-p2-s5-manifest.json"
CheckNotPath "v013-p2-s5-manifest.json"
CheckJsonValid "full-roadmap.json"
CheckJsonValid "Manifest json\v013-p2-s1-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s2-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s3-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s4-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s5-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p2_s4_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p2_complete_through": "v013-p2-s9"'
CheckJsonText "full-roadmap.json" '"v013_p2_s5_json_validity_checks_added": true'
CheckJsonText "full-roadmap.json" '"v013_p2_s5_json_validity_checks_mode": "static-v013-p2-json-validity-checks-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p2_s5_manifest": "Manifest json/v013-p2-s5-manifest.json"'
CheckJsonText "full-roadmap.json" '"json_validity_checks_added_v013_p2_s5": true'
CheckJsonText "full-roadmap.json" '"json_validity_checks_panel_visible_v013_p2_s5": true'
CheckJsonText "full-roadmap.json" '"json_validity_checks_document_added_v013_p2_s5": true'
CheckJsonText "full-roadmap.json" '"json_validity_check_targets_visible_v013_p2_s5": true'
CheckJsonText "full-roadmap.json" '"json_validity_static_parse_checks_added_v013_p2_s5": true'
CheckJsonText "full-roadmap.json" '"slice_manifest_added_v013_p2_s5": true'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p2_s5": false'
CheckJsonText "full-roadmap.json" '"smoke_checker_aligned_v013_p2_s5": true'
CheckJsonText "full-roadmap.json" '"v01_checker_aligned_v013_p2_s5": true'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_check_runner_built": false'
CheckJsonText "full-roadmap.json" '"acceptance_automation_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_router_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p2-s6 run smoke checks"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 2 run smoke checks"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p2-run-smoke"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p2-run-smoke-checks-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s5 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s6 runs smoke checks for Phase 2 review."
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p2_s6_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_smoke_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v01_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "Expected smoke result: RESULT: PASS."
CheckText "apps\master-system\web\routes\master\index.html" "Passing checks alone does not approve this slice."
CheckText "apps\master-system\web\routes\master\index.html" "No live checker runner, UI-triggered checker, runtime route, API route, or automation is built in this slice."
CheckText "docs\ui\v013-p2-s6-master-home-run-smoke-checks.md" "v013-p2-s6 - Phase 2 Run Smoke Checks Panel"
CheckText "docs\checks\v013-p2-s6-run-smoke-checks.md" "v013-p2-s6 Run Smoke Checks"
CheckText "docs\checks\v013-p2-s6-run-smoke-checks.md" "Smoke Checks Added"
CheckText "docs\checks\v013-p2-s6-run-smoke-checks.md" ".\scripts\master_system_v013_p2_s6_check.cmd"
CheckText "docs\checks\v013-p2-s6-run-smoke-checks.md" "RESULT: PASS"
CheckText "docs\reviews\v013-p2-s6-run-smoke-checks-review.md" "v013-p2-s5 is recorded as owner-approved."
CheckText "docs\smoke\v013-p2-s6-run-smoke-checks-check.md" "v013-p2-s6 runs smoke checks through the terminal wrapper."
CheckText "docs\progress\v013-p2-s6-evidence.md" "Run smoke checks panel: added."
CheckText "docs\progress\v013-p2-s6-evidence.md" "Smoke check command visibility: added."
CheckText "docs\progress\v013-p2-s6-evidence.md" "Live checker runner: not built."
CheckText "docs\acceptance-tests\v013-p2-s6.md" "Slice: v013-p2-s6 - Run smoke checks"
CheckText "docs\dev-prompts\v013-p2-s6.md" "Run smoke checks for the static Phase 2 evidence and smoke-check track after v013-p2-s5 owner approval."
CheckPath "docs\ui\v013-p2-s6-master-home-previous-index-snapshot.html.txt"
CheckPath "docs\patches\v013-p2-s6-patch-readme.md"
CheckPath "scripts\master_system_v013_p2_s6_check.cmd"
CheckPath "scripts\master_system_v013_p2_s6_check.ps1"
CheckPath "Manifest json\v013-p2-s6-manifest.json"
CheckNotPath "v013-p2-s6-manifest.json"
CheckJsonValid "full-roadmap.json"
CheckJsonValid "Manifest json\v013-p2-s1-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s2-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s3-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s4-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s5-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s6-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p2_s5_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p2_complete_through": "v013-p2-s9"'
CheckJsonText "full-roadmap.json" '"v013_p2_s6_run_smoke_checks_added": true'
CheckJsonText "full-roadmap.json" '"v013_p2_s6_run_smoke_checks_mode": "static-v013-p2-run-smoke-checks-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p2_s6_manifest": "Manifest json/v013-p2-s6-manifest.json"'
CheckJsonText "full-roadmap.json" '"run_smoke_checks_added_v013_p2_s6": true'
CheckJsonText "full-roadmap.json" '"run_smoke_checks_panel_visible_v013_p2_s6": true'
CheckJsonText "full-roadmap.json" '"run_smoke_checks_document_added_v013_p2_s6": true'
CheckJsonText "full-roadmap.json" '"smoke_check_command_visibility_added_v013_p2_s6": true'
CheckJsonText "full-roadmap.json" '"aggregate_smoke_command_visibility_added_v013_p2_s6": true'
CheckJsonText "full-roadmap.json" '"top_level_v01_command_visibility_added_v013_p2_s6": true'
CheckJsonText "full-roadmap.json" '"expected_result_pass_copy_added_v013_p2_s6": true'
CheckJsonText "full-roadmap.json" '"stop_on_fail_rule_preserved_v013_p2_s6": true'
CheckJsonText "full-roadmap.json" '"slice_manifest_added_v013_p2_s6": true'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p2_s6": false'
CheckJsonText "full-roadmap.json" '"smoke_checker_aligned_v013_p2_s6": true'
CheckJsonText "full-roadmap.json" '"v01_checker_aligned_v013_p2_s6": true'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_check_runner_built": false'
CheckJsonText "full-roadmap.json" '"acceptance_automation_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_router_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p2-s7 FAIL-results review"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 2 FAIL-results review"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p2-fail-results"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p2-fail-results-review-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s6 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s7 reviews FAIL results for Phase 2."
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p2_s7_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "No blocking FAIL results are carried forward."
CheckText "apps\master-system\web\routes\master\index.html" "If RESULT: FAIL appears locally, advancement stops until a small reviewed fix patch resolves it."
CheckText "apps\master-system\web\routes\master\index.html" "Previous checker fixes remain carried forward: v013-p0-s4-fix1, v013-p1-s1-fix1, v013-p1-s2-fix1, and v013-p1-s3-fix2."
CheckText "apps\master-system\web\routes\master\index.html" "Passing checks alone does not approve this slice."
CheckText "docs\ui\v013-p2-s7-master-home-fail-results-review.md" "v013-p2-s7 - Phase 2 FAIL Results Review Panel"
CheckText "docs\governance\v013-p2-s7-fail-results-review.md" "v013-p2-s7 FAIL Results Review Boundary"
CheckText "docs\evidence\v013-p2-s7-fail-results-ledger.md" "No blocking FAIL results are carried forward."
CheckText "docs\reviews\v013-p2-s7-fail-results-review.md" "v013-p2-s6 is recorded as owner-approved."
CheckText "docs\smoke\v013-p2-s7-fail-results-review-check.md" "v013-p2-s7 records static FAIL-results review handling."
CheckText "docs\progress\v013-p2-s7-evidence.md" "Static FAIL-results review panel: added."
CheckText "docs\progress\v013-p2-s7-evidence.md" "No blocking FAIL results are carried forward."
CheckText "docs\progress\v013-p2-s7-evidence.md" "Live FAIL scanner: not built."
CheckText "docs\acceptance-tests\v013-p2-s7.md" "Slice: v013-p2-s7 - Fix any FAIL results"
CheckText "docs\dev-prompts\v013-p2-s7.md" "Add static Phase 2 FAIL-results review copy for the Dev Dashboard roadmap visibility scaffold after v013-p2-s6 owner approval."
CheckPath "docs\ui\v013-p2-s7-master-home-previous-index-snapshot.html.txt"
CheckPath "docs\patches\v013-p2-s7-patch-readme.md"
CheckPath "scripts\master_system_v013_p2_s7_check.cmd"
CheckPath "scripts\master_system_v013_p2_s7_check.ps1"
CheckPath "Manifest json\v013-p2-s7-manifest.json"
CheckNotPath "v013-p2-s7-manifest.json"
CheckJsonValid "full-roadmap.json"
CheckJsonValid "Manifest json\v013-p2-s7-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p2_s6_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p2_complete_through": "v013-p2-s9"'
CheckJsonText "full-roadmap.json" '"v013_p2_s7_fail_results_review_added": true'
CheckJsonText "full-roadmap.json" '"v013_p2_s7_fail_results_review_mode": "static-v013-p2-fail-results-review-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p2_s7_manifest": "Manifest json/v013-p2-s7-manifest.json"'
CheckJsonText "full-roadmap.json" '"fail_results_review_added_v013_p2_s7": true'
CheckJsonText "full-roadmap.json" '"fail_results_panel_visible_v013_p2_s7": true'
CheckJsonText "full-roadmap.json" '"fail_results_document_added_v013_p2_s7": true'
CheckJsonText "full-roadmap.json" '"no_blocking_fail_results_carried_forward_v013_p2_s7": true'
CheckJsonText "full-roadmap.json" '"stop_on_fail_rule_preserved_v013_p2_s7": true'
CheckJsonText "full-roadmap.json" '"previous_checker_fixes_carried_forward_v013_p2_s7": true'
CheckJsonText "full-roadmap.json" '"slice_manifest_added_v013_p2_s7": true'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p2_s7": false'
CheckJsonText "full-roadmap.json" '"smoke_checker_aligned_v013_p2_s7": true'
CheckJsonText "full-roadmap.json" '"v01_checker_aligned_v013_p2_s7": true'
CheckJsonText "full-roadmap.json" '"live_fail_scanner_built": false'
CheckJsonText "full-roadmap.json" '"automatic_fix_runner_built": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_check_runner_built": false'
CheckJsonText "full-roadmap.json" '"acceptance_automation_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_router_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "Checking v013-p2-s8 evidence log"
CheckText "apps\master-system\web\routes\master\index.html" "v013 Phase 2 evidence log"
CheckText "apps\master-system\web\routes\master\index.html" "data-v013-p2-evidence-log"
CheckText "apps\master-system\web\routes\master\index.html" "static-v013-p2-evidence-log-no-runtime"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s7 is recorded as owner-approved."
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s8 records the evidence log for Phase 2."
CheckText "apps\master-system\web\routes\master\index.html" ".\scripts\master_system_v013_p2_s8_check.cmd"
CheckText "apps\master-system\web\routes\master\index.html" "v013-p2-s9 - Owner evidence review gate"
CheckText "apps\master-system\web\routes\master\index.html" "Evidence log remains static, readable, and owner-reviewed."
CheckText "apps\master-system\web\routes\master\index.html" "No live evidence feed, evidence database, automatic evidence logger, or acceptance automation is built."
CheckText "apps\master-system\web\routes\master\index.html" "Passing checks alone does not approve this slice."
CheckText "docs\ui\v013-p2-s8-master-home-evidence-log.md" "v013-p2-s8 - Phase 2 Evidence Log Panel"
CheckText "docs\evidence\v013-p2-s8-evidence-log.md" "v013-p2-s8 Evidence Log"
CheckText "docs\evidence\v013-p2-s8-evidence-log.md" "Required checks list recorded in v013-p2-s1."
CheckText "docs\evidence\v013-p2-s8-evidence-log.md" "No live evidence logger is built."
CheckText "docs\reviews\v013-p2-s8-evidence-log-review.md" "v013-p2-s7 is recorded as owner-approved."
CheckText "docs\smoke\v013-p2-s8-evidence-log-check.md" "v013-p2-s8 records static evidence log handling."
CheckText "docs\progress\v013-p2-s8-evidence.md" "Static evidence log panel: added."
CheckText "docs\progress\v013-p2-s8-evidence.md" "Evidence log ledger: added."
CheckText "docs\progress\v013-p2-s8-evidence.md" "Live evidence logger: not built."
CheckText "docs\acceptance-tests\v013-p2-s8.md" "Slice: v013-p2-s8 - Record evidence log"
CheckText "docs\dev-prompts\v013-p2-s8.md" "Record the static Phase 2 evidence log after v013-p2-s7 owner approval."
CheckPath "docs\ui\v013-p2-s8-master-home-previous-index-snapshot.html.txt"
CheckPath "docs\patches\v013-p2-s8-patch-readme.md"
CheckPath "scripts\master_system_v013_p2_s8_check.cmd"
CheckPath "scripts\master_system_v013_p2_s8_check.ps1"
CheckPath "Manifest json\v013-p2-s8-manifest.json"
CheckNotPath "v013-p2-s8-manifest.json"
CheckJsonValid "full-roadmap.json"
CheckJsonValid "Manifest json\v013-p2-s8-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p2_s7_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p2_complete_through": "v013-p2-s9"'
CheckJsonText "full-roadmap.json" '"v013_p2_s8_evidence_log_recorded": true'
CheckJsonText "full-roadmap.json" '"v013_p2_s8_evidence_log_mode": "static-v013-p2-evidence-log-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p2_s8_manifest": "Manifest json/v013-p2-s8-manifest.json"'
CheckJsonText "full-roadmap.json" '"evidence_log_recorded_v013_p2_s8": true'
CheckJsonText "full-roadmap.json" '"evidence_log_panel_visible_v013_p2_s8": true'
CheckJsonText "full-roadmap.json" '"evidence_log_document_added_v013_p2_s8": true'
CheckJsonText "full-roadmap.json" '"progress_evidence_recorded_v013_p2_s8": true'
CheckJsonText "full-roadmap.json" '"review_evidence_recorded_v013_p2_s8": true'
CheckJsonText "full-roadmap.json" '"smoke_evidence_recorded_v013_p2_s8": true'
CheckJsonText "full-roadmap.json" '"approval_evidence_recorded_v013_p2_s8": true'
CheckJsonText "full-roadmap.json" '"slice_manifest_added_v013_p2_s8": true'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p2_s8": false'
CheckJsonText "full-roadmap.json" '"smoke_checker_aligned_v013_p2_s8": true'
CheckJsonText "full-roadmap.json" '"v01_checker_aligned_v013_p2_s8": true'
CheckJsonText "full-roadmap.json" '"live_evidence_logger_built": false'
CheckJsonText "full-roadmap.json" '"evidence_database_built": false'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_check_runner_built": false'
CheckJsonText "full-roadmap.json" '"acceptance_automation_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_router_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'



CheckText "apps/master-system/web/routes/master/index.html" "v013 Phase 2 owner evidence review gate"
CheckText "apps/master-system/web/routes/master/index.html" "data-v013-p2-owner-evidence-review-gate"
CheckText "apps/master-system/web/routes/master/index.html" "static-v013-p2-owner-evidence-review-gate-no-runtime"
CheckText "apps/master-system/web/routes/master/index.html" "APPROVED: v013-p2-s9"
CheckText "apps/master-system/web/routes/master/index.html" ".\scripts\master_system_v013_p2_s9_check.cmd"
CheckText "apps/master-system/web/routes/master/index.html" "Passing checks alone does not approve this gate."
CheckText "apps/master-system/web/routes/master/index.html" "AI must not approve this gate."
CheckText "apps/master-system/web/routes/master/index.html" "Checker scripts must not approve this gate."
CheckText "apps/master-system/web/routes/master/index.html" "The next phase does not begin automatically."
CheckPath "docs/ui/v013-p2-s9-master-home-owner-evidence-review-gate.md"
CheckPath "docs/governance/v013-p2-s9-owner-evidence-review-gate.md"
CheckPath "docs/evidence/v013-p2-s9-owner-evidence-review-gate-ledger.md"
CheckPath "docs/reviews/v013-p2-s9-owner-evidence-review-gate-review.md"
CheckPath "docs/smoke/v013-p2-s9-owner-evidence-review-gate-check.md"
CheckPath "docs/progress/v013-p2-s9-evidence.md"
CheckPath "docs/acceptance-tests/v013-p2-s9.md"
CheckPath "docs/dev-prompts/v013-p2-s9.md"
CheckText "docs/governance/v013-p2-s9-owner-evidence-review-gate.md" "APPROVED: v013-p2-s9"
CheckText "docs/governance/v013-p2-s9-owner-evidence-review-gate.md" "Passing checks alone does not approve this gate."
CheckText "docs/governance/v013-p2-s9-owner-evidence-review-gate.md" "AI must not approve this gate."
CheckText "docs/governance/v013-p2-s9-owner-evidence-review-gate.md" "Checker scripts must not approve this gate."
CheckText "docs/governance/v013-p2-s9-owner-evidence-review-gate.md" "The next phase does not begin automatically."
CheckText "docs/reviews/v013-p2-s9-owner-evidence-review-gate-review.md" "v013-p2-s8 is recorded as owner-approved."
CheckText "docs/smoke/v013-p2-s9-owner-evidence-review-gate-check.md" "owner evidence review gate"
CheckText "docs/progress/v013-p2-s9-evidence.md" "Owner-only gate rules: recorded."
CheckText "docs/acceptance-tests/v013-p2-s9.md" "Slice: v013-p2-s9 - Owner evidence review gate"
CheckText "docs/dev-prompts/v013-p2-s9.md" "Add the static owner evidence review gate after v013-p2-s8 owner approval."
CheckPath "scripts/master_system_v013_p2_s9_check.cmd"
CheckPath "scripts/master_system_v013_p2_s9_check.ps1"
CheckPath "docs/ui/v013-p2-s9-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v013-p2-s9-manifest.json"
CheckNotPath "v013-p2-s9-manifest.json"
CheckJsonValid "full-roadmap.json"
CheckJsonValid "Manifest json/v013-p2-s9-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p2_s8_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p2_complete_through": "v013-p2-s9"'
CheckJsonText "full-roadmap.json" '"v013_p2_s9_owner_evidence_review_gate_added": true'
CheckJsonText "full-roadmap.json" '"v013_p2_s9_owner_evidence_review_gate_mode": "static-v013-p2-owner-evidence-review-gate-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p2_s9_manifest": "Manifest json/v013-p2-s9-manifest.json"'
CheckJsonText "full-roadmap.json" '"owner_evidence_review_gate_added_v013_p2_s9": true'
CheckJsonText "full-roadmap.json" '"owner_evidence_review_gate_panel_visible_v013_p2_s9": true'
CheckJsonText "full-roadmap.json" '"owner_evidence_review_gate_document_added_v013_p2_s9": true'
CheckJsonText "full-roadmap.json" '"owner_approval_phrase_visible_v013_p2_s9": true'
CheckJsonText "full-roadmap.json" '"ai_checker_no_approval_rules_added_v013_p2_s9": true'
CheckJsonText "full-roadmap.json" '"next_phase_automatic_start_blocked_v013_p2_s9": true'
CheckJsonText "full-roadmap.json" '"slice_manifest_added_v013_p2_s9": true'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p2_s9": false'
CheckJsonText "full-roadmap.json" '"smoke_checker_aligned_v013_p2_s9": true'
CheckJsonText "full-roadmap.json" '"v01_checker_aligned_v013_p2_s9": true'
CheckJsonText "full-roadmap.json" '"live_evidence_logger_built": false'
CheckJsonText "full-roadmap.json" '"evidence_database_built": false'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_check_runner_built": false'
CheckJsonText "full-roadmap.json" '"acceptance_automation_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_router_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


CheckText "apps/master-system/web/routes/master/index.html" "v013 Phase 3 phase evidence review"
CheckText "apps/master-system/web/routes/master/index.html" "data-v013-p3-phase-evidence-review"
CheckText "apps/master-system/web/routes/master/index.html" "static-v013-p3-phase-evidence-review-no-runtime"
CheckText "apps/master-system/web/routes/master/index.html" "v013-p2-s9 is recorded as owner-approved."
CheckText "apps/master-system/web/routes/master/index.html" "v013-p3-s1 reviews all phase evidence before final smoke/regression checks."
CheckText "apps/master-system/web/routes/master/index.html" ".\scripts\master_system_v013_p3_s1_check.cmd"
CheckText "apps/master-system/web/routes/master/index.html" "v013-p3-s2 - Run final smoke/regression checks"
CheckText "apps/master-system/web/routes/master/index.html" "Stop on RESULT: FAIL and make a reviewed fix patch before moving forward."
CheckPath "docs/ui/v013-p3-s1-master-home-phase-evidence-review.md"
CheckPath "docs/evidence/v013-p3-s1-phase-evidence-review-ledger.md"
CheckPath "docs/reviews/v013-p3-s1-phase-evidence-review.md"
CheckPath "docs/smoke/v013-p3-s1-phase-evidence-review-check.md"
CheckPath "docs/progress/v013-p3-s1-evidence.md"
CheckPath "docs/acceptance-tests/v013-p3-s1.md"
CheckPath "docs/dev-prompts/v013-p3-s1.md"
CheckPath "docs/patches/v013-p3-s1-patch-readme.md"
CheckText "docs/evidence/v013-p3-s1-phase-evidence-review-ledger.md" "v013-p0 evidence reviewed"
CheckText "docs/evidence/v013-p3-s1-phase-evidence-review-ledger.md" "v013-p1 evidence reviewed"
CheckText "docs/evidence/v013-p3-s1-phase-evidence-review-ledger.md" "v013-p2 evidence reviewed"
CheckText "docs/reviews/v013-p3-s1-phase-evidence-review.md" "v013-p2-s9 is recorded as owner-approved."
CheckText "docs/smoke/v013-p3-s1-phase-evidence-review-check.md" "v013-p3-s1 reviews all phase evidence before final smoke/regression checks."
CheckText "docs/progress/v013-p3-s1-evidence.md" "Phase 0 evidence reviewed: recorded."
CheckText "docs/progress/v013-p3-s1-evidence.md" "Phase 1 evidence reviewed: recorded."
CheckText "docs/progress/v013-p3-s1-evidence.md" "Phase 2 evidence reviewed: recorded."
CheckText "docs/acceptance-tests/v013-p3-s1.md" "Slice: v013-p3-s1 - Review all phase evidence"
CheckText "docs/dev-prompts/v013-p3-s1.md" "Review all phase evidence after v013-p2-s9 owner approval."
CheckPath "scripts/master_system_v013_p3_s1_check.cmd"
CheckPath "scripts/master_system_v013_p3_s1_check.ps1"
CheckPath "docs/ui/v013-p3-s1-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v013-p3-s1-manifest.json"
CheckNotPath "v013-p3-s1-manifest.json"
CheckJsonValid "full-roadmap.json"
CheckJsonValid "Manifest json/v013-p3-s1-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p2_s9_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p2_complete_through": "v013-p2-s9"'
CheckJsonText "full-roadmap.json" '"v013_p3_active": true'
CheckJsonText "full-roadmap.json" '"v013_p3_s1_phase_evidence_review_added": true'
CheckJsonText "full-roadmap.json" '"v013_p3_s1_phase_evidence_review_mode": "static-v013-p3-phase-evidence-review-no-runtime"'
CheckJsonText "full-roadmap.json" '"v013_p3_s1_manifest": "Manifest json/v013-p3-s1-manifest.json"'
CheckJsonText "full-roadmap.json" '"phase_evidence_review_added_v013_p3_s1": true'
CheckJsonText "full-roadmap.json" '"phase_evidence_review_panel_visible_v013_p3_s1": true'
CheckJsonText "full-roadmap.json" '"phase_evidence_review_document_added_v013_p3_s1": true'
CheckJsonText "full-roadmap.json" '"phase_0_evidence_reviewed_v013_p3_s1": true'
CheckJsonText "full-roadmap.json" '"phase_1_evidence_reviewed_v013_p3_s1": true'
CheckJsonText "full-roadmap.json" '"phase_2_evidence_reviewed_v013_p3_s1": true'
CheckJsonText "full-roadmap.json" '"slice_manifest_added_v013_p3_s1": true'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p3_s1": false'
CheckJsonText "full-roadmap.json" '"smoke_checker_aligned_v013_p3_s1": true'
CheckJsonText "full-roadmap.json" '"v01_checker_aligned_v013_p3_s1": true'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_check_runner_built": false'
CheckJsonText "full-roadmap.json" '"acceptance_automation_built": false'
CheckJsonText "full-roadmap.json" '"evidence_database_built": false'
CheckJsonText "full-roadmap.json" '"dev_dashboard_runtime_built": false'
CheckJsonText "full-roadmap.json" '"runtime_dashboard_built": false'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_router_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"javascript_added": false'
CheckJsonText "full-roadmap.json" '"enabled_controls_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'


Write-Host ""
Write-Host "v013-p3-s2 final smoke/regression checks"
CheckText "apps/master-system/web/routes/master/index.html" "v013 Phase 3 final smoke/regression checks"
CheckText "apps/master-system/web/routes/master/index.html" "v013-p3-s2 runs final static smoke/regression checks before FAIL-result review."
CheckText "apps/master-system/web/routes/master/index.html" "Run .\scripts\master_system_v013_p3_s2_check.cmd and expect RESULT: PASS."
CheckText "apps/master-system/web/routes/master/index.html" "Run .\scripts\master_system_smoke_check.cmd and .\scripts\master_system_v01_check.cmd as static repository checks."
CheckPath "docs/ui/v013-p3-s2-master-home-final-smoke-regression-checks.md"
CheckPath "docs/evidence/v013-p3-s2-final-smoke-regression-ledger.md"
CheckPath "docs/reviews/v013-p3-s2-final-smoke-regression-checks.md"
CheckPath "docs/smoke/v013-p3-s2-final-smoke-regression-check.md"
CheckPath "docs/progress/v013-p3-s2-evidence.md"
CheckPath "docs/acceptance-tests/v013-p3-s2.md"
CheckPath "docs/dev-prompts/v013-p3-s2.md"
CheckPath "docs/patches/v013-p3-s2-patch-readme.md"
CheckText "docs/evidence/v013-p3-s2-final-smoke-regression-ledger.md" "Current slice checker recorded: .\scripts\master_system_v013_p3_s2_check.cmd"
CheckText "docs/evidence/v013-p3-s2-final-smoke-regression-ledger.md" "Aggregate smoke checker recorded: .\scripts\master_system_smoke_check.cmd"
CheckText "docs/evidence/v013-p3-s2-final-smoke-regression-ledger.md" "Top-level v0.1 checker recorded: .\scripts\master_system_v01_check.cmd"
CheckText "docs/evidence/v013-p3-s2-final-smoke-regression-ledger.md" "Expected result recorded: RESULT: PASS"
CheckText "docs/evidence/v013-p3-s2-final-smoke-regression-ledger.md" "Stop-on-FAIL rule recorded: make a reviewed fix patch before moving forward."
CheckText "docs/reviews/v013-p3-s2-final-smoke-regression-checks.md" "v013-p3-s1 is recorded as owner-approved."
CheckText "docs/smoke/v013-p3-s2-final-smoke-regression-check.md" "v013-p3-s2 runs final static smoke/regression checks before FAIL-result review."
CheckText "docs/progress/v013-p3-s2-evidence.md" "Current checker command: .\scripts\master_system_v013_p3_s2_check.cmd"
CheckText "docs/progress/v013-p3-s2-evidence.md" "Aggregate smoke command: .\scripts\master_system_smoke_check.cmd"
CheckText "docs/progress/v013-p3-s2-evidence.md" "Top-level v0.1 checker command: .\scripts\master_system_v01_check.cmd"
CheckText "docs/progress/v013-p3-s2-evidence.md" "Stop on RESULT: FAIL: recorded."
CheckText "docs/acceptance-tests/v013-p3-s2.md" "Slice: v013-p3-s2 - Run final smoke/regression checks"
CheckText "docs/dev-prompts/v013-p3-s2.md" "Run final smoke/regression checks after v013-p3-s1 owner approval."
CheckPath "scripts/master_system_v013_p3_s2_check.cmd"
CheckPath "scripts/master_system_v013_p3_s2_check.ps1"
CheckPath "docs/ui/v013-p3-s2-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v013-p3-s2-manifest.json"
CheckNotPath "v013-p3-s2-manifest.json"
CheckJsonValid "full-roadmap.json"
CheckJsonValid "Manifest json/v013-p3-s2-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p3_s2_manifest": "Manifest json/v013-p3-s2-manifest.json"'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"final_smoke_regression_checks_added_v013_p3_s2": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p3_s2": false'.Replace('\"','"')


Write-Host ""
Write-Host "v013-p3-s3 FAIL-results review"
CheckText "apps/master-system/web/routes/master/index.html" "v013 Phase 3 FAIL-results review"
CheckText "apps/master-system/web/routes/master/index.html" "v013-p3-s3 records the final FAIL-results review before roadmap and manifest updates."
CheckText "apps/master-system/web/routes/master/index.html" "Run .\scripts\master_system_v013_p3_s3_check.cmd and expect RESULT: PASS."
CheckText "apps/master-system/web/routes/master/index.html" "No blocking FAIL results are carried forward from the packaged static validation state."
CheckPath "docs/ui/v013-p3-s3-master-home-fail-results-review.md"
CheckPath "docs/evidence/v013-p3-s3-fail-results-review-ledger.md"
CheckPath "docs/reviews/v013-p3-s3-fail-results-review.md"
CheckPath "docs/smoke/v013-p3-s3-fail-results-review-check.md"
CheckPath "docs/progress/v013-p3-s3-evidence.md"
CheckPath "docs/acceptance-tests/v013-p3-s3.md"
CheckPath "docs/dev-prompts/v013-p3-s3.md"
CheckPath "docs/patches/v013-p3-s3-patch-readme.md"
CheckText "docs/evidence/v013-p3-s3-fail-results-review-ledger.md" "No blocking FAIL results are carried forward."
CheckText "docs/evidence/v013-p3-s3-fail-results-review-ledger.md" "Stop on RESULT: FAIL and make a reviewed fix patch before moving forward."
CheckText "docs/evidence/v013-p3-s3-fail-results-review-ledger.md" "Previous checker fixes remain carried forward: v013-p0-s4-fix1, v013-p1-s1-fix1, v013-p1-s2-fix1, and v013-p1-s3-fix2."
CheckText "docs/reviews/v013-p3-s3-fail-results-review.md" "v013-p3-s2 is recorded as owner-approved."
CheckText "docs/smoke/v013-p3-s3-fail-results-review-check.md" "v013-p3-s3 records final static FAIL-results review before roadmap and manifest updates."
CheckText "docs/progress/v013-p3-s3-evidence.md" "Current checker command: .\scripts\master_system_v013_p3_s3_check.cmd"
CheckText "docs/progress/v013-p3-s3-evidence.md" "No blocking FAIL results carried forward: recorded."
CheckText "docs/progress/v013-p3-s3-evidence.md" "Stop on RESULT: FAIL: recorded."
CheckText "docs/acceptance-tests/v013-p3-s3.md" "Slice: v013-p3-s3 - Fix any FAIL results"
CheckText "docs/dev-prompts/v013-p3-s3.md" "Fix any FAIL results after v013-p3-s2 owner approval."
CheckPath "scripts/master_system_v013_p3_s3_check.cmd"
CheckPath "scripts/master_system_v013_p3_s3_check.ps1"
CheckPath "docs/ui/v013-p3-s3-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v013-p3-s3-manifest.json"
CheckNotPath "v013-p3-s3-manifest.json"
CheckJsonValid "full-roadmap.json"
CheckJsonValid "Manifest json/v013-p3-s3-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p3_s3_manifest": "Manifest json/v013-p3-s3-manifest.json"'
CheckJsonText "full-roadmap.json" '"fail_results_review_added_v013_p3_s3": true'
CheckJsonText "full-roadmap.json" '"no_blocking_fail_results_carried_forward_v013_p3_s3": true'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p3_s3": false'
CheckJsonText "full-roadmap.json" '"live_fail_scanner_built": false'
CheckJsonText "full-roadmap.json" '"automatic_fix_runner_built": false'


Write-Host ""
Write-Host "v013-p3-s4 roadmap and manifest updates"
CheckText "apps/master-system/web/routes/master/index.html" "v013 Phase 3 roadmap and manifest updates"
CheckText "apps/master-system/web/routes/master/index.html" "v013-p3-s4 updates roadmap and manifest records for the static v013 Phase 3 closeout track."
CheckText "apps/master-system/web/routes/master/index.html" "Manifest json/v013-p3-s4-manifest.json"
CheckText "apps/master-system/web/routes/master/index.html" "v013-p3-s5 - Update release notes"
CheckPath "docs/ui/v013-p3-s4-master-home-roadmap-manifest-updates.md"
CheckPath "docs/evidence/v013-p3-s4-roadmap-manifest-updates-ledger.md"
CheckPath "docs/reviews/v013-p3-s4-roadmap-manifest-updates.md"
CheckPath "docs/smoke/v013-p3-s4-roadmap-manifest-updates-check.md"
CheckPath "docs/progress/v013-p3-s4-evidence.md"
CheckPath "docs/acceptance-tests/v013-p3-s4.md"
CheckPath "docs/dev-prompts/v013-p3-s4.md"
CheckPath "docs/patches/v013-p3-s4-patch-readme.md"
CheckText "docs/evidence/v013-p3-s4-roadmap-manifest-updates-ledger.md" "Previous owner-approved slice recorded: v013-p3-s3."
CheckText "docs/evidence/v013-p3-s4-roadmap-manifest-updates-ledger.md" "Current review slice recorded: v013-p3-s4."
CheckText "docs/evidence/v013-p3-s4-roadmap-manifest-updates-ledger.md" "Next owner-gated slice recorded: v013-p3-s5 - Update release notes."
CheckText "docs/evidence/v013-p3-s4-roadmap-manifest-updates-ledger.md" "Manifest path recorded: Manifest json/v013-p3-s4-manifest.json."
CheckText "docs/evidence/v013-p3-s4-roadmap-manifest-updates-ledger.md" "Root-level slice manifest added: false."
CheckText "docs/reviews/v013-p3-s4-roadmap-manifest-updates.md" "v013-p3-s3 is recorded as owner-approved."
CheckText "docs/smoke/v013-p3-s4-roadmap-manifest-updates-check.md" "Run .\scripts\master_system_v013_p3_s4_check.cmd and expect RESULT: PASS."
CheckText "docs/progress/v013-p3-s4-evidence.md" "Current checker command: .\scripts\master_system_v013_p3_s4_check.cmd"
CheckText "docs/progress/v013-p3-s4-evidence.md" "Roadmap update recorded: full-roadmap.json and full-roadmap.md aligned to v013-p3-s4."
CheckText "docs/progress/v013-p3-s4-evidence.md" "Manifest update recorded: Manifest json/v013-p3-s4-manifest.json added."
CheckText "docs/acceptance-tests/v013-p3-s4.md" "Slice: v013-p3-s4 - Update roadmap and manifests"
CheckText "docs/dev-prompts/v013-p3-s4.md" "Update roadmap and manifest records after v013-p3-s3 owner approval."
CheckText "README.md" "Current slice: v014-p1-s9"
CheckText "full-roadmap.md" "Current slice: v014-p1-s9"
CheckText "full-roadmap.md" "## v013-p3-s4 - Update roadmap and manifests"
CheckPath "scripts/master_system_v013_p3_s4_check.cmd"
CheckPath "scripts/master_system_v013_p3_s4_check.ps1"
CheckPath "docs/ui/v013-p3-s4-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v013-p3-s4-manifest.json"
CheckNotPath "v013-p3-s4-manifest.json"
CheckJsonValid "full-roadmap.json"
CheckJsonValid "Manifest json/v013-p3-s4-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p3_s3_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v013_p3_complete_through": "v013-p3-s8"'
CheckJsonText "full-roadmap.json" '"v013_p3_s4_manifest": "Manifest json/v013-p3-s4-manifest.json"'
CheckJsonText "full-roadmap.json" '"roadmap_manifest_updates_added_v013_p3_s4": true'
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p3_s4": false'
CheckJsonText "full-roadmap.json" '"roadmap_auto_advance_built": false'
CheckJsonText "full-roadmap.json" '"manifest_auto_writer_built": false'


Write-Host ""
Write-Host "v013-p3-s5 release notes update"
CheckText "apps/master-system/web/routes/master/index.html" "v013 Phase 3 release notes update"
CheckText "apps/master-system/web/routes/master/index.html" "data-v013-p3-release-notes-update"
CheckText "apps/master-system/web/routes/master/index.html" "static-v013-p3-release-notes-update-no-runtime"
CheckText "apps/master-system/web/routes/master/index.html" "v013-p3-s4 is recorded as owner-approved."
CheckText "apps/master-system/web/routes/master/index.html" "v013-p3-s5 updates release notes for the static v013 Phase 3 closeout track."
CheckText "apps/master-system/web/routes/master/index.html" "docs/releases/v013-p3-s5-release-notes.md"
CheckText "apps/master-system/web/routes/master/index.html" "v013-p3-s6 - Add rollback/rescue summary"
CheckPath "docs/ui/v013-p3-s5-master-home-release-notes-update.md"
CheckPath "docs/releases/v013-p3-s5-release-notes.md"
CheckPath "docs/evidence/v013-p3-s5-release-notes-update-ledger.md"
CheckPath "docs/reviews/v013-p3-s5-release-notes-update.md"
CheckPath "docs/smoke/v013-p3-s5-release-notes-update-check.md"
CheckPath "docs/progress/v013-p3-s5-evidence.md"
CheckPath "docs/acceptance-tests/v013-p3-s5.md"
CheckPath "docs/dev-prompts/v013-p3-s5.md"
CheckPath "docs/patches/v013-p3-s5-patch-readme.md"
CheckText "docs/releases/v013-p3-s5-release-notes.md" "Slice: v013-p3-s5 - Update release notes"
CheckText "docs/releases/v013-p3-s5-release-notes.md" "No release publish"
CheckText "docs/releases/v0.1.0-notes.md" "## v013-p3-s5 - Update release notes"
CheckText "docs/evidence/v013-p3-s5-release-notes-update-ledger.md" "Release notes path recorded: docs/releases/v013-p3-s5-release-notes.md."
CheckText "docs/evidence/v013-p3-s5-release-notes-update-ledger.md" "Release published: false."
CheckText "docs/evidence/v013-p3-s5-release-notes-update-ledger.md" "Git tag created: false."
CheckText "docs/reviews/v013-p3-s5-release-notes-update.md" "v013-p3-s4 is recorded as owner-approved."
CheckText "docs/smoke/v013-p3-s5-release-notes-update-check.md" "Run .\scripts\master_system_v013_p3_s5_check.cmd and expect RESULT: PASS."
CheckText "docs/progress/v013-p3-s5-evidence.md" "Current checker command: .\scripts\master_system_v013_p3_s5_check.cmd"
CheckText "docs/acceptance-tests/v013-p3-s5.md" "Slice: v013-p3-s5 - Update release notes"
CheckText "docs/dev-prompts/v013-p3-s5.md" "Update release notes after v013-p3-s4 owner approval."
CheckPath "scripts/master_system_v013_p3_s5_check.cmd"
CheckPath "scripts/master_system_v013_p3_s5_check.ps1"
CheckPath "docs/ui/v013-p3-s5-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v013-p3-s5-manifest.json"
CheckNotPath "v013-p3-s5-manifest.json"
CheckJsonValid "full-roadmap.json"
CheckJsonValid "Manifest json/v013-p3-s5-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p3_s4_owner_approved": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"v013_p3_complete_through": "v013-p3-s8"'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"v013_p3_s5_manifest": "Manifest json/v013-p3-s5-manifest.json"'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"release_notes_update_added_v013_p3_s5": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"release_notes_document_added_v013_p3_s5": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"master_release_notes_updated_v013_p3_s5": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p3_s5": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"release_published": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"deployment_performed": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"github_push_performed": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"git_tag_created": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"live_checker_runner_built": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"ui_triggered_check_runner_built": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"api_route_added": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"javascript_added": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"command_runner_added": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"automation_enabled": false'.Replace('\"','"')


Write-Host ""
Write-Host "v013-p3-s6 rollback/rescue summary"
CheckText "apps/master-system/web/routes/master/index.html" "v013 Phase 3 rollback/rescue summary"
CheckText "apps/master-system/web/routes/master/index.html" "data-v013-p3-rollback-rescue-summary"
CheckText "apps/master-system/web/routes/master/index.html" "static-v013-p3-rollback-rescue-summary-no-runtime"
CheckText "apps/master-system/web/routes/master/index.html" "v013-p3-s5 is recorded as owner-approved."
CheckText "apps/master-system/web/routes/master/index.html" "v013-p3-s6 adds the static rollback/rescue summary for owner review."
CheckText "apps/master-system/web/routes/master/index.html" "docs/rollback/v013-p3-s6-rollback-rescue-summary.md"
CheckText "apps/master-system/web/routes/master/index.html" "v013-p3-s7 - Record owner decision"
CheckPath "docs/ui/v013-p3-s6-master-home-rollback-rescue-summary.md"
CheckPath "docs/rollback/v013-p3-s6-rollback-rescue-summary.md"
CheckPath "docs/evidence/v013-p3-s6-rollback-rescue-summary-ledger.md"
CheckPath "docs/reviews/v013-p3-s6-rollback-rescue-summary.md"
CheckPath "docs/smoke/v013-p3-s6-rollback-rescue-summary-check.md"
CheckPath "docs/progress/v013-p3-s6-evidence.md"
CheckPath "docs/acceptance-tests/v013-p3-s6.md"
CheckPath "docs/dev-prompts/v013-p3-s6.md"
CheckPath "docs/patches/v013-p3-s6-patch-readme.md"
CheckText "docs/rollback/v013-p3-s6-rollback-rescue-summary.md" "Slice: v013-p3-s6 - Add rollback/rescue summary"
CheckText "docs/rollback/v013-p3-s6-rollback-rescue-summary.md" "No rollback script is executed."
CheckText "docs/rollback/v013-p3-s6-rollback-rescue-summary.md" "No automatic rollback is built."
CheckText "docs/rollback/v013-p3-s6-rollback-rescue-summary.md" "Owner approval required: APPROVED: v013-p3-s6."
CheckText "docs/releases/v0.1.0-notes.md" "## v013-p3-s6 - Add rollback/rescue summary"
CheckText "docs/evidence/v013-p3-s6-rollback-rescue-summary-ledger.md" "Rollback/rescue summary path recorded: docs/rollback/v013-p3-s6-rollback-rescue-summary.md."
CheckText "docs/evidence/v013-p3-s6-rollback-rescue-summary-ledger.md" "No rollback script is executed."
CheckText "docs/evidence/v013-p3-s6-rollback-rescue-summary-ledger.md" "Release published: false."
CheckText "docs/reviews/v013-p3-s6-rollback-rescue-summary.md" "v013-p3-s5 is recorded as owner-approved."
CheckText "docs/smoke/v013-p3-s6-rollback-rescue-summary-check.md" "Run .\scripts\master_system_v013_p3_s6_check.cmd and expect RESULT: PASS."
CheckText "docs/progress/v013-p3-s6-evidence.md" "Current checker command: .\scripts\master_system_v013_p3_s6_check.cmd"
CheckText "docs/acceptance-tests/v013-p3-s6.md" "Slice: v013-p3-s6 - Add rollback/rescue summary"
CheckText "docs/dev-prompts/v013-p3-s6.md" "Add rollback/rescue summary after v013-p3-s5 owner approval."
CheckPath "scripts/master_system_v013_p3_s6_check.cmd"
CheckPath "scripts/master_system_v013_p3_s6_check.ps1"
CheckPath "docs/ui/v013-p3-s6-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v013-p3-s6-manifest.json"
CheckNotPath "v013-p3-s6-manifest.json"
CheckJsonValid "full-roadmap.json"
CheckJsonValid "Manifest json/v013-p3-s6-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p3_s5_owner_approved": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"v013_p3_complete_through": "v013-p3-s8"'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"v013_p3_s6_manifest": "Manifest json/v013-p3-s6-manifest.json"'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"rollback_rescue_summary_added_v013_p3_s6": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"rollback_rescue_summary_document_added_v013_p3_s6": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"manual_rescue_path_documented_v013_p3_s6": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p3_s6": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"rollback_script_executed": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"automatic_rollback_built": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"live_rescue_runner_built": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"ui_file_overwrite_built": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"release_published": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"deployment_performed": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"github_push_performed": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"git_tag_created": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"api_route_added": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"javascript_added": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"command_runner_added": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"automation_enabled": false'.Replace('\"','"')


Write-Host ""
Write-Host "v013-p3-s7 owner decision record"
CheckText "apps/master-system/web/routes/master/index.html" "v013 Phase 3 owner decision record"
CheckText "apps/master-system/web/routes/master/index.html" "data-v013-p3-owner-decision-record"
CheckText "apps/master-system/web/routes/master/index.html" "static-v013-p3-owner-decision-record-no-runtime"
CheckText "apps/master-system/web/routes/master/index.html" "APPROVED: v013-p3-s6 is recorded."
CheckText "apps/master-system/web/routes/master/index.html" "v013-p3-s7 records the owner decision for review."
CheckText "apps/master-system/web/routes/master/index.html" "docs/governance/v013-p3-s7-owner-decision-record.md"
CheckText "apps/master-system/web/routes/master/index.html" "v013-p3-s8 - Lock phase/version"
CheckPath "docs/ui/v013-p3-s7-master-home-owner-decision-record.md"
CheckPath "docs/governance/v013-p3-s7-owner-decision-record.md"
CheckPath "docs/evidence/v013-p3-s7-owner-decision-record-ledger.md"
CheckPath "docs/reviews/v013-p3-s7-owner-decision-record.md"
CheckPath "docs/smoke/v013-p3-s7-owner-decision-record-check.md"
CheckPath "docs/progress/v013-p3-s7-evidence.md"
CheckPath "docs/acceptance-tests/v013-p3-s7.md"
CheckPath "docs/dev-prompts/v013-p3-s7.md"
CheckPath "docs/patches/v013-p3-s7-patch-readme.md"
CheckText "docs/governance/v013-p3-s7-owner-decision-record.md" "Slice: v013-p3-s7 - Record owner decision"
CheckText "docs/governance/v013-p3-s7-owner-decision-record.md" "Owner decision recorded: APPROVED: v013-p3-s6."
CheckText "docs/governance/v013-p3-s7-owner-decision-record.md" "No phase/version lock is built."
CheckText "docs/governance/v013-p3-s7-owner-decision-record.md" "Passing checks alone does not approve this slice. Thor must approve with: APPROVED: v013-p3-s7."
CheckText "docs/releases/v0.1.0-notes.md" "## v013-p3-s7 - Record owner decision"
CheckText "docs/evidence/v013-p3-s7-owner-decision-record-ledger.md" "Owner decision record path: docs/governance/v013-p3-s7-owner-decision-record.md."
CheckText "docs/evidence/v013-p3-s7-owner-decision-record-ledger.md" "Phase/version lock built: false."
CheckText "docs/evidence/v013-p3-s7-owner-decision-record-ledger.md" "Release published: false."
CheckText "docs/reviews/v013-p3-s7-owner-decision-record.md" "v013-p3-s6 is recorded as owner-approved."
CheckText "docs/smoke/v013-p3-s7-owner-decision-record-check.md" "Run .\scripts\master_system_v013_p3_s7_check.cmd and expect RESULT: PASS."
CheckText "docs/progress/v013-p3-s7-evidence.md" "Current checker command: .\scripts\master_system_v013_p3_s7_check.cmd"
CheckText "docs/acceptance-tests/v013-p3-s7.md" "Slice: v013-p3-s7 - Record owner decision"
CheckText "docs/dev-prompts/v013-p3-s7.md" "Record owner decision after v013-p3-s6 owner approval."
CheckPath "scripts/master_system_v013_p3_s7_check.cmd"
CheckPath "scripts/master_system_v013_p3_s7_check.ps1"
CheckPath "docs/ui/v013-p3-s7-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v013-p3-s7-manifest.json"
CheckNotPath "v013-p3-s7-manifest.json"
CheckJsonValid "full-roadmap.json"
CheckJsonValid "Manifest json/v013-p3-s7-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p3_s6_owner_approved": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"v013_p3_complete_through": "v013-p3-s8"'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"v013_p3_s7_manifest": "Manifest json/v013-p3-s7-manifest.json"'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"owner_decision_recorded_v013_p3_s7": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"owner_decision_document_added_v013_p3_s7": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"phase_version_lock_built_v013_p3_s7": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p3_s7": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"phase_version_lock_built": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"release_published": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"deployment_performed": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"github_push_performed": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"git_tag_created": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"api_route_added": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"javascript_added": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"command_runner_added": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"automation_enabled": false'.Replace('\"','"')


Write-Host "v013-p3-s8 phase/version lock"
CheckText "apps/master-system/web/routes/master/index.html" "v013 Phase 3 phase/version lock"
CheckText "apps/master-system/web/routes/master/index.html" "data-v013-p3-phase-version-lock"
CheckText "apps/master-system/web/routes/master/index.html" "static-v013-p3-phase-version-lock-no-runtime"
CheckText "apps/master-system/web/routes/master/index.html" "APPROVED: v013-p3-s7 is recorded."
CheckText "apps/master-system/web/routes/master/index.html" "v013-p3-s8 records the static phase/version lock for review."
CheckText "apps/master-system/web/routes/master/index.html" "docs/governance/v013-p3-s8-phase-version-lock.md"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p0-s1 - List docs existence checks"
CheckPath "docs/ui/v013-p3-s8-master-home-phase-version-lock.md"
CheckPath "docs/governance/v013-p3-s8-phase-version-lock.md"
CheckPath "docs/evidence/v013-p3-s8-phase-version-lock-ledger.md"
CheckPath "docs/reviews/v013-p3-s8-phase-version-lock.md"
CheckPath "docs/smoke/v013-p3-s8-phase-version-lock-check.md"
CheckPath "docs/progress/v013-p3-s8-evidence.md"
CheckPath "docs/acceptance-tests/v013-p3-s8.md"
CheckPath "docs/dev-prompts/v013-p3-s8.md"
CheckPath "docs/patches/v013-p3-s8-patch-readme.md"
CheckText "docs/governance/v013-p3-s8-phase-version-lock.md" "Slice: v013-p3-s8 - Lock phase/version"
CheckText "docs/governance/v013-p3-s8-phase-version-lock.md" "Owner decision recorded: APPROVED: v013-p3-s7."
CheckText "docs/governance/v013-p3-s8-phase-version-lock.md" "v013 is locked for owner review complete through v013-p3-s7."
CheckText "docs/governance/v013-p3-s8-phase-version-lock.md" "v014 is prepared and locked."
CheckText "docs/governance/v013-p3-s8-phase-version-lock.md" "The next version does not begin automatically."
CheckText "docs/governance/v013-p3-s8-phase-version-lock.md" "Passing checks alone does not approve this slice. Thor must approve with: APPROVED: v013-p3-s8."
CheckText "docs/releases/v0.1.0-notes.md" "## v013-p3-s8 - Lock phase/version"
CheckText "docs/evidence/v013-p3-s8-phase-version-lock-ledger.md" "Phase/version lock record path: docs/governance/v013-p3-s8-phase-version-lock.md."
CheckText "docs/evidence/v013-p3-s8-phase-version-lock-ledger.md" "v014 prepared locked: true."
CheckText "docs/evidence/v013-p3-s8-phase-version-lock-ledger.md" "Release published: false."
CheckText "docs/reviews/v013-p3-s8-phase-version-lock.md" "v013-p3-s7 is recorded as owner-approved."
CheckText "docs/smoke/v013-p3-s8-phase-version-lock-check.md" "Run .\scripts\master_system_v013_p3_s8_check.cmd and expect RESULT: PASS."
CheckText "docs/progress/v013-p3-s8-evidence.md" "Current checker command: .\scripts\master_system_v013_p3_s8_check.cmd"
CheckText "docs/acceptance-tests/v013-p3-s8.md" "Slice: v013-p3-s8 - Lock phase/version"
CheckText "docs/dev-prompts/v013-p3-s8.md" "Lock phase/version after v013-p3-s7 owner approval."
CheckPath "scripts/master_system_v013_p3_s8_check.cmd"
CheckPath "scripts/master_system_v013_p3_s8_check.ps1"
CheckPath "docs/ui/v013-p3-s8-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v013-p3-s8-manifest.json"
CheckNotPath "v013-p3-s8-manifest.json"
CheckJsonValid "full-roadmap.json"
CheckJsonValid "Manifest json/v013-p3-s8-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p3_s7_owner_approved": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"v013_p3_complete_through": "v013-p3-s8"'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"v013_p3_s8_manifest": "Manifest json/v013-p3-s8-manifest.json"'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"v013_p3_s8_phase_version_lock_added": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"phase_version_lock_document_added_v013_p3_s8": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"v014_prepared_locked": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"v014_next_version_started": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"next_phase_started": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v013_p3_s8": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"phase_version_lock_built": true'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"phase_version_lock_runtime_built": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"release_published": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"deployment_performed": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"github_push_performed": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"git_tag_created": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"api_route_added": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"javascript_added": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"command_runner_added": false'.Replace('\"','"')
CheckJsonText "full-roadmap.json" '"automation_enabled": false'.Replace('\"','"')



Write-Host ""
Write-Host "v014-p0-s1 docs existence checks list"
CheckText "apps/master-system/web/routes/master/index.html" "v014 Phase 0 docs existence checks list"
CheckText "apps/master-system/web/routes/master/index.html" "data-v014-p0-docs-existence-checks"
CheckText "apps/master-system/web/routes/master/index.html" "static-v014-p0-docs-existence-checks-list-no-runtime"
CheckText "apps/master-system/web/routes/master/index.html" "APPROVED: v013-p3-s8 is recorded."
CheckText "apps/master-system/web/routes/master/index.html" "v014-p0-s1 lists docs existence checks for owner review."
CheckText "apps/master-system/web/routes/master/index.html" "docs/ui/v014-p0-s1-master-home-docs-existence-checks.md"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p0-s2 - List route/file existence checks"
CheckPath "docs/ui/v014-p0-s1-master-home-docs-existence-checks.md"
CheckPath "docs/evidence/v014-p0-s1-docs-existence-checks-ledger.md"
CheckPath "docs/reviews/v014-p0-s1-docs-existence-checks.md"
CheckPath "docs/smoke/v014-p0-s1-docs-existence-checks-check.md"
CheckPath "docs/progress/v014-p0-s1-evidence.md"
CheckPath "docs/acceptance-tests/v014-p0-s1.md"
CheckPath "docs/dev-prompts/v014-p0-s1.md"
CheckPath "docs/patches/v014-p0-s1-patch-readme.md"
CheckText "docs/ui/v014-p0-s1-master-home-docs-existence-checks.md" "This slice starts the v014 smoke-check and acceptance-evidence polish track"
CheckText "docs/ui/v014-p0-s1-master-home-docs-existence-checks.md" "docs/architecture/master-system-overview.md"
CheckText "docs/ui/v014-p0-s1-master-home-docs-existence-checks.md" "docs/governance/thor-approval-gate.md"
CheckText "docs/evidence/v014-p0-s1-docs-existence-checks-ledger.md" "Docs existence list path: docs/ui/v014-p0-s1-master-home-docs-existence-checks.md."
CheckText "docs/evidence/v014-p0-s1-docs-existence-checks-ledger.md" "Docs existence checks listed: true."
CheckText "docs/evidence/v014-p0-s1-docs-existence-checks-ledger.md" "Release published: false."
CheckText "docs/reviews/v014-p0-s1-docs-existence-checks.md" "v013-p3-s8 is recorded as owner-approved."
CheckText "docs/smoke/v014-p0-s1-docs-existence-checks-check.md" "Run .\scripts\master_system_v014_p0_s1_check.cmd and expect RESULT: PASS."
CheckText "docs/progress/v014-p0-s1-evidence.md" "Current checker command: .\scripts\master_system_v014_p0_s1_check.cmd"
CheckText "docs/acceptance-tests/v014-p0-s1.md" "Slice: v014-p0-s1 - List docs existence checks"
CheckText "docs/dev-prompts/v014-p0-s1.md" "List docs existence checks after v013-p3-s8 owner approval."
CheckPath "scripts/master_system_v014_p0_s1_check.cmd"
CheckPath "scripts/master_system_v014_p0_s1_check.ps1"
CheckPath "docs/ui/v014-p0-s1-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v014-p0-s1-manifest.json"
CheckNotPath "v014-p0-s1-manifest.json"
CheckJsonValid "full-roadmap.json"
CheckJsonValid "Manifest json/v014-p0-s1-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v013_p3_s8_owner_approved": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_started_by_owner_after_v013_lock": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_planning_track_active": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_p0_s1_manifest": "Manifest json/v014-p0-s1-manifest.json"'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"docs_existence_checks_listed_v014_p0_s1": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"docs_existence_checks_implemented_v014_p0_s1": false'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"root_level_slice_manifest_added_v014_p0_s1": false'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"release_published": false'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"deployment_performed": false'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"github_push_performed": false'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"git_tag_created": false'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"api_route_added": false'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"javascript_added": false'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"command_runner_added": false'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"automation_enabled": false'.Replace('"','"')



Write-Host ""
Write-Host "v014-p0-s2 route/file existence checks list"
CheckText "README.md" "Current slice: v014-p1-s9"
CheckText "full-roadmap.md" "Current slice: v014-p1-s9"
CheckText "apps/master-system/web/routes/master/index.html" "v014 Phase 0 route/file existence checks list"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p0-s2 lists route/file existence checks for owner review."
CheckText "apps/master-system/web/routes/master/index.html" "docs/ui/v014-p0-s2-master-home-route-file-existence-checks.md"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p0-s3 - List required README and foundation anchors"
CheckPath "docs/ui/v014-p0-s2-master-home-route-file-existence-checks.md"
CheckPath "docs/evidence/v014-p0-s2-route-file-existence-checks-ledger.md"
CheckPath "docs/reviews/v014-p0-s2-route-file-existence-checks.md"
CheckPath "docs/smoke/v014-p0-s2-route-file-existence-checks-check.md"
CheckPath "docs/progress/v014-p0-s2-evidence.md"
CheckPath "docs/acceptance-tests/v014-p0-s2.md"
CheckPath "docs/dev-prompts/v014-p0-s2.md"
CheckPath "docs/patches/v014-p0-s2-patch-readme.md"
CheckText "docs/ui/v014-p0-s2-master-home-route-file-existence-checks.md" "This slice continues the v014 smoke-check and acceptance-evidence polish track"
CheckText "docs/ui/v014-p0-s2-master-home-route-file-existence-checks.md" "apps/master-system/web/routes/master/index.html"
CheckText "docs/ui/v014-p0-s2-master-home-route-file-existence-checks.md" "apps/master-system/route-contracts/master-route.json"
CheckText "docs/evidence/v014-p0-s2-route-file-existence-checks-ledger.md" "Route/file existence list path: docs/ui/v014-p0-s2-master-home-route-file-existence-checks.md."
CheckText "docs/evidence/v014-p0-s2-route-file-existence-checks-ledger.md" "Static route file targets listed: true."
CheckText "docs/evidence/v014-p0-s2-route-file-existence-checks-ledger.md" "Route contract file targets listed: true."
CheckText "docs/evidence/v014-p0-s2-route-file-existence-checks-ledger.md" "Release published: false."
CheckText "docs/reviews/v014-p0-s2-route-file-existence-checks.md" "v014-p0-s1 is recorded as owner-approved."
CheckText "docs/smoke/v014-p0-s2-route-file-existence-checks-check.md" "Run .\scripts\master_system_v014_p0_s2_check.cmd and expect RESULT: PASS."
CheckText "docs/progress/v014-p0-s2-evidence.md" "Current checker command: .\scripts\master_system_v014_p0_s2_check.cmd"
CheckText "docs/acceptance-tests/v014-p0-s2.md" "Slice: v014-p0-s2 - List route/file existence checks"
CheckText "docs/dev-prompts/v014-p0-s2.md" "List route/file existence checks after v014-p0-s1 owner approval."
CheckText "docs/releases/v0.1.0-notes.md" "## v014-p0-s2 - List route/file existence checks"
CheckPath "docs/ui/v014-p0-s2-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v014-p0-s2-manifest.json"
CheckNotPath "v014-p0-s2-manifest.json"
CheckPath "scripts/master_system_v014_p0_s2_check.cmd"
CheckPath "scripts/master_system_v014_p0_s2_check.ps1"
CheckJsonValid "Manifest json/v014-p0-s2-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"route_file_existence_checks_listed_v014_p0_s2": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_p0_s2_manifest": "Manifest json/v014-p0-s2-manifest.json"'.Replace('"','"')
CheckJsonText "Manifest json/v014-p0-s2-manifest.json" '"route_file_checks_implemented": false'.Replace('"','"')
CheckText "docs/patches/v014-p0-s2-patch-readme.md" "No live checker runner, UI-triggered checker, route crawler"



Write-Host ""
Write-Host "v014-p0-s3 README/foundation anchors list"
CheckText "README.md" "Current slice: v014-p1-s9"
CheckText "full-roadmap.md" "Current slice: v014-p1-s9"
CheckText "apps/master-system/web/routes/master/index.html" "v014 Phase 0 README/foundation anchors list"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p0-s3 lists required README and foundation anchors for owner review."
CheckText "apps/master-system/web/routes/master/index.html" "docs/ui/v014-p0-s3-master-home-readme-foundation-anchors.md"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p0-s4 - List roadmap expansion checks"
CheckPath "docs/ui/v014-p0-s3-master-home-readme-foundation-anchors.md"
CheckPath "docs/evidence/v014-p0-s3-readme-foundation-anchors-ledger.md"
CheckPath "docs/reviews/v014-p0-s3-readme-foundation-anchors.md"
CheckPath "docs/smoke/v014-p0-s3-readme-foundation-anchors-check.md"
CheckPath "docs/progress/v014-p0-s3-evidence.md"
CheckPath "docs/acceptance-tests/v014-p0-s3.md"
CheckPath "docs/dev-prompts/v014-p0-s3.md"
CheckPath "docs/patches/v014-p0-s3-patch-readme.md"
CheckText "docs/ui/v014-p0-s3-master-home-readme-foundation-anchors.md" "This slice continues the v014 smoke-check and acceptance-evidence polish track"
CheckText "docs/ui/v014-p0-s3-master-home-readme-foundation-anchors.md" "Master System is platform-level, not Roadside-only"
CheckText "docs/ui/v014-p0-s3-master-home-readme-foundation-anchors.md" "Passing checks alone does not approve work"
CheckText "docs/evidence/v014-p0-s3-readme-foundation-anchors-ledger.md" "README/foundation anchor list path: docs/ui/v014-p0-s3-master-home-readme-foundation-anchors.md."
CheckText "docs/evidence/v014-p0-s3-readme-foundation-anchors-ledger.md" "README anchors listed: true."
CheckText "docs/evidence/v014-p0-s3-readme-foundation-anchors-ledger.md" "Foundation anchors listed: true."
CheckText "docs/evidence/v014-p0-s3-readme-foundation-anchors-ledger.md" "Release published: false."
CheckText "docs/reviews/v014-p0-s3-readme-foundation-anchors.md" "v014-p0-s2 is recorded as owner-approved."
CheckText "docs/smoke/v014-p0-s3-readme-foundation-anchors-check.md" "Run .\scripts\master_system_v014_p0_s3_check.cmd and expect RESULT: PASS."
CheckText "docs/progress/v014-p0-s3-evidence.md" "Current checker command: .\scripts\master_system_v014_p0_s3_check.cmd"
CheckText "docs/acceptance-tests/v014-p0-s3.md" "Slice: v014-p0-s3 - List required README and foundation anchors"
CheckText "docs/dev-prompts/v014-p0-s3.md" "List required README and foundation anchors after v014-p0-s2 owner approval."
CheckText "docs/releases/v0.1.0-notes.md" "## v014-p0-s3 - List required README and foundation anchors"
CheckPath "docs/ui/v014-p0-s3-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v014-p0-s3-manifest.json"
CheckNotPath "v014-p0-s3-manifest.json"
CheckPath "scripts/master_system_v014_p0_s3_check.cmd"
CheckPath "scripts/master_system_v014_p0_s3_check.ps1"
CheckJsonValid "Manifest json/v014-p0-s3-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v014_p0_s2_owner_approved": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_p0_s3_readme_foundation_anchors_listed": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_p0_s3_manifest": "Manifest json/v014-p0-s3-manifest.json"'.Replace('"','"')
CheckJsonText "Manifest json/v014-p0-s3-manifest.json" '"readme_foundation_checks_implemented": false'.Replace('"','"')
CheckText "docs/patches/v014-p0-s3-patch-readme.md" "No live checker runner, UI-triggered checker, route crawler"


CheckPath "docs\\architecture\\master-system-overview.md"
CheckPath "docs\\architecture\\environment-boundaries.md"
CheckPath "docs\\architecture\\client-server-boundary.md"
CheckPath "docs\\architecture\\data-boundary.md"
CheckPath "docs\\architecture\\safety-and-approval-boundary.md"
CheckPath "docs\\architecture\\edge-watchdog-boundary.md"
CheckPath "docs\\architecture\\master-ai-planned-architecture.md"
CheckPath "docs\\architecture\\lab-ai-planned-architecture.md"
CheckPath "docs\\architecture\\local-model-planned-architecture.md"
CheckPath "docs\\architecture\\ai-handoff-planned-architecture.md"
CheckPath "docs\\architecture\\ai-risk-and-rollback-planned-architecture.md"

CheckPath "docs\architecture\master-ai-planned-architecture.md"
CheckPath "docs\architecture\lab-ai-planned-architecture.md"
CheckPath "docs\architecture\local-model-planned-architecture.md"
CheckPath "docs\architecture\ai-handoff-planned-architecture.md"
CheckPath "docs\architecture\ai-risk-and-rollback-planned-architecture.md"
CheckPath "docs\ai\master-ai-boundary.md"
CheckPath "docs\ai\lab-ai-boundary.md"
CheckPath "docs\ai\local-model-boundary.md"
CheckPath "docs\ai\ai-handoff-boundary.md"
CheckPath "docs\ai\ai-risk-rollback-boundary.md"

CheckPath "docs\architecture\edge-watchdog-boundary.md"
CheckPath "docs\edge\edge-node-boundary.md"
CheckPath "docs\edge\master-edge-node-01-boundary.md"
CheckPath "docs\edge\outage-alert-boundary.md"
CheckPath "docs\edge\restart-and-self-healing-boundary.md"


Write-Host ""
Write-Host "v014-p0-s4 roadmap expansion checks list"
CheckText "README.md" "Current slice: v014-p1-s9"
CheckText "full-roadmap.md" "Current slice: v014-p1-s9"
CheckText "apps/master-system/web/routes/master/index.html" "v014 Phase 0 roadmap expansion checks list"
CheckText "apps/master-system/web/routes/master/index.html" "data-v014-p0-roadmap-expansion-checks"
CheckText "apps/master-system/web/routes/master/index.html" "static-v014-p0-roadmap-expansion-checks-list-no-runtime"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p0-s4 lists roadmap expansion checks for owner review."
CheckText "apps/master-system/web/routes/master/index.html" "docs/ui/v014-p0-s4-master-home-roadmap-expansion-checks.md"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p0-s5 - List placeholder tracker checks"
CheckPath "docs/ui/v014-p0-s4-master-home-roadmap-expansion-checks.md"
CheckPath "docs/evidence/v014-p0-s4-roadmap-expansion-checks-ledger.md"
CheckPath "docs/reviews/v014-p0-s4-roadmap-expansion-checks.md"
CheckPath "docs/smoke/v014-p0-s4-roadmap-expansion-checks-check.md"
CheckPath "docs/progress/v014-p0-s4-evidence.md"
CheckPath "docs/acceptance-tests/v014-p0-s4.md"
CheckPath "docs/dev-prompts/v014-p0-s4.md"
CheckPath "docs/patches/v014-p0-s4-patch-readme.md"
CheckText "docs/ui/v014-p0-s4-master-home-roadmap-expansion-checks.md" "This slice continues the v014 smoke-check and acceptance-evidence polish track"
CheckText "docs/ui/v014-p0-s4-master-home-roadmap-expansion-checks.md" "approved_expansion_model keeps the v012-p1-s4 expanded build-depth rule."
CheckText "docs/ui/v014-p0-s4-master-home-roadmap-expansion-checks.md" "v014-p1-s5 - Add roadmap expansion checks"
CheckText "docs/evidence/v014-p0-s4-roadmap-expansion-checks-ledger.md" "Roadmap expansion check list path: docs/ui/v014-p0-s4-master-home-roadmap-expansion-checks.md."
CheckText "docs/evidence/v014-p0-s4-roadmap-expansion-checks-ledger.md" "Roadmap expansion checks listed: true."
CheckText "docs/evidence/v014-p0-s4-roadmap-expansion-checks-ledger.md" "Roadmap expansion checks implemented: false."
CheckText "docs/evidence/v014-p0-s4-roadmap-expansion-checks-ledger.md" "Release published: false."
CheckText "docs/reviews/v014-p0-s4-roadmap-expansion-checks.md" "v014-p0-s3 is recorded as owner-approved."
CheckText "docs/smoke/v014-p0-s4-roadmap-expansion-checks-check.md" "Run .\scripts\master_system_v014_p0_s4_check.cmd and expect RESULT: PASS."
CheckText "docs/progress/v014-p0-s4-evidence.md" "Current checker command: .\scripts\master_system_v014_p0_s4_check.cmd"
CheckText "docs/acceptance-tests/v014-p0-s4.md" "Slice: v014-p0-s4 - List roadmap expansion checks"
CheckText "docs/dev-prompts/v014-p0-s4.md" "List roadmap expansion checks after v014-p0-s3 owner approval."
CheckText "docs/releases/v0.1.0-notes.md" "## v014-p0-s4 - List roadmap expansion checks"
CheckPath "docs/ui/v014-p0-s4-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v014-p0-s4-manifest.json"
CheckNotPath "v014-p0-s4-manifest.json"
CheckPath "scripts/master_system_v014_p0_s4_check.cmd"
CheckPath "scripts/master_system_v014_p0_s4_check.ps1"
CheckJsonValid "Manifest json/v014-p0-s4-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v014_p0_s3_owner_approved": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_p0_s4_roadmap_expansion_checks_listed": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_p0_s4_manifest": "Manifest json/v014-p0-s4-manifest.json"'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"roadmap_expansion_checks_implemented_v014_p0_s4": false'.Replace('"','"')
CheckJsonText "Manifest json/v014-p0-s4-manifest.json" '"roadmap_expansion_checks_implemented": false'.Replace('"','"')
CheckText "docs/patches/v014-p0-s4-patch-readme.md" "No live checker runner, UI-triggered checker, roadmap parser"



Write-Host ""
Write-Host "v014-p0-s5 placeholder tracker checks list"
CheckText "README.md" "Current slice: v014-p1-s9"
CheckText "full-roadmap.md" "Current slice: v014-p1-s9"
CheckText "apps/master-system/web/routes/master/index.html" "v014 Phase 0 placeholder tracker checks list"
CheckText "apps/master-system/web/routes/master/index.html" "data-v014-p0-placeholder-tracker-checks"
CheckText "apps/master-system/web/routes/master/index.html" "static-v014-p0-placeholder-tracker-checks-list-no-runtime"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p0-s5 lists placeholder tracker checks for owner review."
CheckText "apps/master-system/web/routes/master/index.html" "docs/ui/v014-p0-s5-master-home-placeholder-tracker-checks.md"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p0-s6 - Define PASS/FAIL output cleanup rules"
CheckPath "docs/ui/v014-p0-s5-master-home-placeholder-tracker-checks.md"
CheckPath "docs/evidence/v014-p0-s5-placeholder-tracker-checks-ledger.md"
CheckPath "docs/reviews/v014-p0-s5-placeholder-tracker-checks.md"
CheckPath "docs/smoke/v014-p0-s5-placeholder-tracker-checks-check.md"
CheckPath "docs/progress/v014-p0-s5-evidence.md"
CheckPath "docs/acceptance-tests/v014-p0-s5.md"
CheckPath "docs/dev-prompts/v014-p0-s5.md"
CheckPath "docs/patches/v014-p0-s5-patch-readme.md"
CheckText "docs/ui/v014-p0-s5-master-home-placeholder-tracker-checks.md" "This slice continues the v014 smoke-check and acceptance-evidence polish track"
CheckText "docs/ui/v014-p0-s5-master-home-placeholder-tracker-checks.md" "docs/tracking/missing-deferred-tracker.md exists and states a listed item is not permission to build it."
CheckText "docs/ui/v014-p0-s5-master-home-placeholder-tracker-checks.md" "docs/architecture/environment-boundaries.md keeps placeholder-to-runtime promotion blocked without owner approval."
CheckText "docs/evidence/v014-p0-s5-placeholder-tracker-checks-ledger.md" "Placeholder tracker check list path: docs/ui/v014-p0-s5-master-home-placeholder-tracker-checks.md."
CheckText "docs/evidence/v014-p0-s5-placeholder-tracker-checks-ledger.md" "Placeholder tracker checks listed: true."
CheckText "docs/evidence/v014-p0-s5-placeholder-tracker-checks-ledger.md" "Placeholder tracker checks implemented: false."
CheckText "docs/evidence/v014-p0-s5-placeholder-tracker-checks-ledger.md" "Release published: false."
CheckText "docs/reviews/v014-p0-s5-placeholder-tracker-checks.md" "v014-p0-s4 is recorded as owner-approved."
CheckText "docs/smoke/v014-p0-s5-placeholder-tracker-checks-check.md" "Run .\scripts\master_system_v014_p0_s5_check.cmd and expect RESULT: PASS."
CheckText "docs/progress/v014-p0-s5-evidence.md" "Current checker command: .\scripts\master_system_v014_p0_s5_check.cmd"
CheckText "docs/acceptance-tests/v014-p0-s5.md" "Slice: v014-p0-s5 - List placeholder tracker checks"
CheckText "docs/dev-prompts/v014-p0-s5.md" "List placeholder tracker checks after v014-p0-s4 owner approval."
CheckText "docs/releases/v0.1.0-notes.md" "## v014-p0-s5 - List placeholder tracker checks"
CheckPath "docs/ui/v014-p0-s5-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v014-p0-s5-manifest.json"
CheckNotPath "v014-p0-s5-manifest.json"
CheckPath "scripts/master_system_v014_p0_s5_check.cmd"
CheckPath "scripts/master_system_v014_p0_s5_check.ps1"
CheckJsonValid "Manifest json/v014-p0-s5-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v014_p0_s4_owner_approved": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_p0_s5_placeholder_tracker_checks_listed": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_p0_s5_manifest": "Manifest json/v014-p0-s5-manifest.json"'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"placeholder_tracker_checks_implemented_v014_p0_s5": false'.Replace('"','"')
CheckJsonText "Manifest json/v014-p0-s5-manifest.json" '"placeholder_tracker_checks_implemented": false'.Replace('"','"')
CheckText "docs/patches/v014-p0-s5-patch-readme.md" "No live checker runner, UI-triggered checker, placeholder tracker parser"



Write-Host ""
Write-Host "v014-p0-s6 PASS/FAIL output cleanup rules"
CheckText "README.md" "Current slice: v014-p1-s9"
CheckText "full-roadmap.md" "Current slice: v014-p1-s9"
CheckText "apps/master-system/web/routes/master/index.html" "v014 Phase 0 PASS/FAIL output cleanup rules"
CheckText "apps/master-system/web/routes/master/index.html" "data-v014-p0-pass-fail-output-cleanup-rules"
CheckText "apps/master-system/web/routes/master/index.html" "static-v014-p0-pass-fail-output-cleanup-rules-no-runtime"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p0-s6 defines PASS/FAIL output cleanup rules for owner review."
CheckText "apps/master-system/web/routes/master/index.html" "docs/ui/v014-p0-s6-master-home-pass-fail-output-cleanup-rules.md"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p0-s7 - Owner smoke-scope gate"
CheckPath "docs/ui/v014-p0-s6-master-home-pass-fail-output-cleanup-rules.md"
CheckPath "docs/evidence/v014-p0-s6-pass-fail-output-cleanup-rules-ledger.md"
CheckPath "docs/reviews/v014-p0-s6-pass-fail-output-cleanup-rules.md"
CheckPath "docs/smoke/v014-p0-s6-pass-fail-output-cleanup-rules-check.md"
CheckPath "docs/progress/v014-p0-s6-evidence.md"
CheckPath "docs/acceptance-tests/v014-p0-s6.md"
CheckPath "docs/dev-prompts/v014-p0-s6.md"
CheckPath "docs/patches/v014-p0-s6-patch-readme.md"
CheckText "docs/ui/v014-p0-s6-master-home-pass-fail-output-cleanup-rules.md" "This slice continues the v014 smoke-check and acceptance-evidence polish track"
CheckText "docs/ui/v014-p0-s6-master-home-pass-fail-output-cleanup-rules.md" "Emit exactly one final RESULT line"
CheckText "docs/ui/v014-p0-s6-master-home-pass-fail-output-cleanup-rules.md" "Do not convert checker cleanup rules into automatic acceptance."
CheckText "docs/evidence/v014-p0-s6-pass-fail-output-cleanup-rules-ledger.md" "PASS/FAIL output cleanup rule path: docs/ui/v014-p0-s6-master-home-pass-fail-output-cleanup-rules.md."
CheckText "docs/evidence/v014-p0-s6-pass-fail-output-cleanup-rules-ledger.md" "PASS/FAIL output cleanup rules defined: true."
CheckText "docs/evidence/v014-p0-s6-pass-fail-output-cleanup-rules-ledger.md" "PASS/FAIL output cleanup implementation built: false."
CheckText "docs/evidence/v014-p0-s6-pass-fail-output-cleanup-rules-ledger.md" "Release published: false."
CheckText "docs/reviews/v014-p0-s6-pass-fail-output-cleanup-rules.md" "v014-p0-s5 is recorded as owner-approved."
CheckText "docs/smoke/v014-p0-s6-pass-fail-output-cleanup-rules-check.md" "Run .\scripts\master_system_v014_p0_s6_check.cmd and expect RESULT: PASS."
CheckText "docs/progress/v014-p0-s6-evidence.md" "Current checker command: .\scripts\master_system_v014_p0_s6_check.cmd"
CheckText "docs/acceptance-tests/v014-p0-s6.md" "Slice: v014-p0-s6 - Define PASS/FAIL output cleanup rules"
CheckText "docs/dev-prompts/v014-p0-s6.md" "Define PASS/FAIL output cleanup rules after v014-p0-s5 owner approval."
CheckText "docs/releases/v0.1.0-notes.md" "## v014-p0-s6 - Define PASS/FAIL output cleanup rules"
CheckPath "docs/ui/v014-p0-s6-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v014-p0-s6-manifest.json"
CheckNotPath "v014-p0-s6-manifest.json"
CheckPath "scripts/master_system_v014_p0_s6_check.cmd"
CheckPath "scripts/master_system_v014_p0_s6_check.ps1"
CheckJsonValid "Manifest json/v014-p0-s6-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v014_p0_s5_owner_approved": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_p0_s6_pass_fail_output_cleanup_rules_defined": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_p0_s6_manifest": "Manifest json/v014-p0-s6-manifest.json"'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"pass_fail_output_cleanup_implemented_v014_p0_s6": false'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"checker_output_formatter_implemented_v014_p0_s6": false'.Replace('"','"')
CheckJsonText "Manifest json/v014-p0-s6-manifest.json" '"pass_fail_output_cleanup_implemented": false'.Replace('"','"')
CheckText "docs/patches/v014-p0-s6-patch-readme.md" "No live checker runner, UI-triggered checker, checker output formatter implementation"



Write-Host ""
Write-Host "v014-p0-s7 owner smoke-scope gate"
CheckText "README.md" "Current slice: v014-p1-s9"
CheckText "full-roadmap.md" "Current slice: v014-p1-s9"
CheckText "apps/master-system/web/routes/master/index.html" "v014 Phase 0 owner smoke-scope gate"
CheckText "apps/master-system/web/routes/master/index.html" "data-v014-p0-owner-smoke-scope-gate"
CheckText "apps/master-system/web/routes/master/index.html" "static-v014-p0-owner-smoke-scope-gate-no-runtime"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p0-s7 records the owner smoke-scope gate for review."
CheckText "apps/master-system/web/routes/master/index.html" "docs/governance/v014-p0-s7-owner-smoke-scope-gate.md"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p1-s1 - Add docs existence checks"
CheckPath "docs/ui/v014-p0-s7-master-home-owner-smoke-scope-gate.md"
CheckPath "docs/governance/v014-p0-s7-owner-smoke-scope-gate.md"
CheckPath "docs/evidence/v014-p0-s7-owner-smoke-scope-gate-ledger.md"
CheckPath "docs/reviews/v014-p0-s7-owner-smoke-scope-gate.md"
CheckPath "docs/smoke/v014-p0-s7-owner-smoke-scope-gate-check.md"
CheckPath "docs/progress/v014-p0-s7-evidence.md"
CheckPath "docs/acceptance-tests/v014-p0-s7.md"
CheckPath "docs/dev-prompts/v014-p0-s7.md"
CheckPath "docs/patches/v014-p0-s7-patch-readme.md"
CheckText "docs/ui/v014-p0-s7-master-home-owner-smoke-scope-gate.md" "This slice records the owner smoke-scope gate for v014."
CheckText "docs/ui/v014-p0-s7-master-home-owner-smoke-scope-gate.md" "Allowed future smoke-check scope"
CheckText "docs/ui/v014-p0-s7-master-home-owner-smoke-scope-gate.md" "Phase 1 remains locked until Thor explicitly approves v014-p0-s7."
CheckText "docs/governance/v014-p0-s7-owner-smoke-scope-gate.md" "This gate closes v014 Phase 0 planning"
CheckText "docs/governance/v014-p0-s7-owner-smoke-scope-gate.md" "Only after that approval may the repo proceed to v014-p1-s1 - Add docs existence checks."
CheckText "docs/evidence/v014-p0-s7-owner-smoke-scope-gate-ledger.md" "Owner smoke-scope gate path: docs/governance/v014-p0-s7-owner-smoke-scope-gate.md."
CheckText "docs/evidence/v014-p0-s7-owner-smoke-scope-gate-ledger.md" "Owner smoke-scope gate recorded: true."
CheckText "docs/evidence/v014-p0-s7-owner-smoke-scope-gate-ledger.md" "Phase 1 started automatically: false."
CheckText "docs/evidence/v014-p0-s7-owner-smoke-scope-gate-ledger.md" "Checker updates implemented in this slice: false."
CheckText "docs/reviews/v014-p0-s7-owner-smoke-scope-gate.md" "v014-p0-s6 is recorded as owner-approved."
CheckText "docs/smoke/v014-p0-s7-owner-smoke-scope-gate-check.md" "Run .\scripts/master_system_v014_p0_s7_check.cmd and expect RESULT: PASS."
CheckText "docs/progress/v014-p0-s7-evidence.md" "Current checker command: .\scripts/master_system_v014_p0_s7_check.cmd"
CheckText "docs/acceptance-tests/v014-p0-s7.md" "Slice: v014-p0-s7 - Owner smoke-scope gate"
CheckText "docs/dev-prompts/v014-p0-s7.md" "Record the owner smoke-scope gate after v014-p0-s6 owner approval."
CheckText "docs/releases/v0.1.0-notes.md" "## v014-p0-s7 - Owner smoke-scope gate"
CheckPath "docs/ui/v014-p0-s7-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v014-p0-s7-manifest.json"
CheckNotPath "v014-p0-s7-manifest.json"
CheckPath "scripts/master_system_v014_p0_s7_check.cmd"
CheckPath "scripts/master_system_v014_p0_s7_check.ps1"
CheckJsonValid "Manifest json/v014-p0-s7-manifest.json"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v014_p0_s6_owner_approved": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_p0_s7_owner_smoke_scope_gate_recorded": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_p0_s7_manifest": "Manifest json/v014-p0-s7-manifest.json"'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"phase1_started_automatically_v014_p0_s7": false'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"checker_updates_implemented_v014_p0_s7": false'.Replace('"','"')
CheckJsonText "Manifest json/v014-p0-s7-manifest.json" '"phase1_started_automatically": false'.Replace('"','"')
CheckJsonText "Manifest json/v014-p0-s7-manifest.json" '"checker_updates_implemented_in_this_slice": false'.Replace('"','"')
CheckText "docs/patches/v014-p0-s7-patch-readme.md" "No live checker runner, UI-triggered checker, checker implementation change"


Write-Host ""
Write-Host "v014-p1-s1 docs existence checks"
CheckText "README.md" "Current slice: v014-p1-s9"
CheckText "full-roadmap.md" "Current slice: v014-p1-s9"
CheckText "apps/master-system/web/routes/master/index.html" "v014 Phase 1 docs existence checks"
CheckText "apps/master-system/web/routes/master/index.html" "data-v014-p1-docs-existence-checks"
CheckText "apps/master-system/web/routes/master/index.html" "static-v014-p1-docs-existence-checks-implemented-no-runtime"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p1-s1 implements docs existence checks for owner review."
CheckText "apps/master-system/web/routes/master/index.html" "23 documentation targets are asserted with static CheckPath checks."
CheckText "apps/master-system/web/routes/master/index.html" "v014-p1-s2 - Add route existence checks"
CheckPath "docs/ui/v014-p1-s1-master-home-docs-existence-checks-implementation.md"
CheckPath "docs/evidence/v014-p1-s1-docs-existence-checks-implementation-ledger.md"
CheckPath "docs/reviews/v014-p1-s1-docs-existence-checks-implementation.md"
CheckPath "docs/smoke/v014-p1-s1-docs-existence-checks-implementation-check.md"
CheckPath "docs/progress/v014-p1-s1-evidence.md"
CheckPath "docs/acceptance-tests/v014-p1-s1.md"
CheckPath "docs/dev-prompts/v014-p1-s1.md"
CheckPath "docs/patches/v014-p1-s1-patch-readme.md"
CheckPath "docs/ui/v014-p1-s1-master-home-previous-index-snapshot.html.txt"
CheckText "docs/ui/v014-p1-s1-master-home-docs-existence-checks-implementation.md" "This slice starts v014 Phase 1 smoke-check updates."
CheckText "docs/ui/v014-p1-s1-master-home-docs-existence-checks-implementation.md" "Documentation existence targets implemented"
CheckText "docs/ui/v014-p1-s1-master-home-docs-existence-checks-implementation.md" "No live checker runner is built."
CheckText "docs/evidence/v014-p1-s1-docs-existence-checks-implementation-ledger.md" "Docs existence checks implemented in aggregate smoke checker: true."
CheckText "docs/evidence/v014-p1-s1-docs-existence-checks-implementation-ledger.md" "Docs existence check target count: 23."
CheckText "docs/evidence/v014-p1-s1-docs-existence-checks-implementation-ledger.md" "Route crawler built: false."
CheckText "docs/reviews/v014-p1-s1-docs-existence-checks-implementation.md" "v014-p0-s7 is recorded as owner-approved."
CheckText "docs/smoke/v014-p1-s1-docs-existence-checks-implementation-check.md" "Run .\scripts/master_system_v014_p1_s1_check.cmd and expect RESULT: PASS."
CheckText "docs/progress/v014-p1-s1-evidence.md" "Current checker command: .\scripts/master_system_v014_p1_s1_check.cmd"
CheckText "docs/acceptance-tests/v014-p1-s1.md" "Slice: v014-p1-s1 - Add docs existence checks"
CheckText "docs/dev-prompts/v014-p1-s1.md" "Add docs existence checks after v014-p0-s7 owner approval."
CheckText "docs/releases/v0.1.0-notes.md" "## v014-p1-s1 - Add docs existence checks"
CheckPath "Manifest json/v014-p1-s1-manifest.json"
CheckNotPath "v014-p1-s1-manifest.json"
CheckPath "scripts/master_system_v014_p1_s1_check.cmd"
CheckPath "scripts/master_system_v014_p1_s1_check.ps1"
CheckJsonValid "Manifest json/v014-p1-s1-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v014_p0_s7_owner_approved": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_p1_s1_docs_existence_checks_added": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"docs_existence_checks_implemented_v014_p1_s1": true'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"docs_existence_check_target_count_v014_p1_s1": 23'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"v014_p1_s1_manifest": "Manifest json/v014-p1-s1-manifest.json"'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"live_checker_runner_built_v014_p1_s1": false'.Replace('"','"')
CheckJsonText "full-roadmap.json" '"route_crawler_built_v014_p1_s1": false'.Replace('"','"')
CheckJsonText "Manifest json/v014-p1-s1-manifest.json" '"docs_existence_checks_implemented": true'.Replace('"','"')
CheckJsonText "Manifest json/v014-p1-s1-manifest.json" '"docs_existence_check_target_count": 23'.Replace('"','"')
CheckJsonText "Manifest json/v014-p1-s1-manifest.json" '"live_checker_runner_built": false'.Replace('"','"')
CheckText "docs/patches/v014-p1-s1-patch-readme.md" "No live checker runner, UI-triggered checker, route crawler"

Write-Host ""
Write-Host "v014-p1-s1 implemented documentation existence targets"
CheckPath "README.md"
CheckPath "full-roadmap.json"
CheckPath "full-roadmap.md"
CheckPath "docs/README.md"
CheckPath "docs/releases/v0.1.0-notes.md"
CheckPath "docs/architecture/master-system-overview.md"
CheckPath "docs/architecture/environment-boundaries.md"
CheckPath "docs/architecture/client-server-boundary.md"
CheckPath "docs/architecture/data-boundary.md"
CheckPath "docs/architecture/safety-and-approval-boundary.md"
CheckPath "docs/governance/thor-approval-gate.md"
CheckPath "docs/governance/v013-p3-s8-phase-version-lock.md"
CheckPath "docs/ui/v014-p0-s1-master-home-docs-existence-checks.md"
CheckPath "docs/evidence/v014-p0-s1-docs-existence-checks-ledger.md"
CheckPath "docs/reviews/v014-p0-s1-docs-existence-checks.md"
CheckPath "docs/smoke/v014-p0-s1-docs-existence-checks-check.md"
CheckPath "docs/progress/v014-p0-s1-evidence.md"
CheckPath "docs/acceptance-tests/v014-p0-s1.md"
CheckPath "docs/dev-prompts/v014-p0-s1.md"
CheckPath "docs/patches/v014-p0-s1-patch-readme.md"
CheckPath "Manifest json/v014-p0-s1-manifest.json"
CheckPath "scripts/master_system_v014_p0_s1_check.cmd"
CheckPath "scripts/master_system_v014_p0_s1_check.ps1"



Write-Host ""
Write-Host "v014-p1-s1-fix1 current phase checker alignment"
CheckText "apps/master-system/web/routes/master/index.html" "v014-p1-s1-fix1 current phase checker alignment"
CheckText "apps/master-system/web/routes/master/index.html" "RESULT: FAIL (35 issue(s))"
CheckText "apps/master-system/web/routes/master/index.html" "current_phase checker expectations now point to v014-p1."
CheckText "docs/fixes/v014-p1-s1-fix1-current-phase-checker-alignment.md" "stale assertions caused a FAIL result"
CheckText "docs/fixes/v014-p1-s1-fix1-current-phase-checker-alignment.md" "v014-p1-s1 remains the current review slice."
CheckText "docs/smoke/v014-p1-s1-fix1-current-phase-checker-alignment-check.md" "Run:"
CheckText "docs/reviews/v014-p1-s1-fix1-current-phase-checker-alignment.md" "Failure cause identified"
CheckText "docs/progress/v014-p1-s1-fix1-evidence.md" "RESULT: FAIL (35 issue(s))"
CheckText "docs/acceptance-tests/v014-p1-s1-fix1.md" "Slice: v014-p1-s1-fix1 - Current phase checker alignment"
CheckText "docs/dev-prompts/v014-p1-s1-fix1.md" "Fix the v014-p1-s1 checker failure without advancing to v014-p1-s2."
CheckText "docs/patches/v014-p1-s1-fix1-patch-readme.md" "You may also rerun the original v014-p1-s1 checker"
CheckPath "Manifest json/v014-p1-s1-fix1-manifest.json"
CheckNotPath "v014-p1-s1-fix1-manifest.json"
CheckPath "scripts/master_system_v014_p1_s1_fix1_check.cmd"
CheckPath "scripts/master_system_v014_p1_s1_fix1_check.ps1"
CheckJsonValid "Manifest json/v014-p1-s1-fix1-manifest.json"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v014_p1_s1_fix1_checker_phase_alignment": true'
CheckJsonText "full-roadmap.json" '"v014_p1_s1_fix1_failed_issue_count_reported": 35'
CheckJsonText "full-roadmap.json" '"v014_p1_s1_fix1_manifest": "Manifest json/v014-p1-s1-fix1-manifest.json"'
CheckJsonText "full-roadmap.json" '"v014_p1_s1_fix1_current_slice_preserved": "v014-p1-s1"'
CheckJsonText "full-roadmap.json" '"v014_p1_s1_fix1_next_slice_preserved": "v014-p1-s2 - Add route existence checks"'
CheckJsonText "Manifest json/v014-p1-s1-fix1-manifest.json" '"fix_type": "checker-alignment-only-no-runtime"'
CheckJsonText "Manifest json/v014-p1-s1-fix1-manifest.json" '"current_phase_expectation_aligned_to": "v014-p1"'
CheckJsonText "Manifest json/v014-p1-s1-fix1-manifest.json" '"stale_current_phase_expectation_removed": "v014-p0"'
CheckText "docs/releases/v0.1.0-notes.md" "## v014-p1-s1-fix1 - Current phase checker alignment"
CheckText "README.md" "## v014-p1-s1-fix1 Checker Alignment"
CheckText "full-roadmap.md" "## v014-p1-s1-fix1 - Current phase checker alignment"


Write-Host ""
Write-Host "v014-p1-s2 implemented route/file existence targets"
CheckPath "docs/ui/v014-p1-s2-master-home-route-existence-checks-implementation.md"
CheckPath "docs/evidence/v014-p1-s2-route-existence-checks-implementation-ledger.md"
CheckPath "docs/reviews/v014-p1-s2-route-existence-checks-implementation.md"
CheckPath "docs/smoke/v014-p1-s2-route-existence-checks-implementation-check.md"
CheckPath "docs/progress/v014-p1-s2-evidence.md"
CheckPath "docs/acceptance-tests/v014-p1-s2.md"
CheckPath "docs/dev-prompts/v014-p1-s2.md"
CheckPath "docs/patches/v014-p1-s2-patch-readme.md"
CheckPath "docs/ui/v014-p1-s2-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v014-p1-s2-manifest.json"
CheckPath "scripts/master_system_v014_p1_s2_check.cmd"
CheckPath "scripts/master_system_v014_p1_s2_check.ps1"
CheckNotPath "v014-p1-s2-manifest.json"
CheckJsonValid "Manifest json/v014-p1-s2-manifest.json"
CheckText "apps/master-system/web/routes/master/index.html" "v014 Phase 1 route existence checks"
CheckText "apps/master-system/web/routes/master/index.html" "31 static route HTML targets are asserted with CheckPath checks."
CheckText "apps/master-system/web/routes/master/index.html" "42 route contract targets are asserted with CheckPath checks."
CheckText "docs/ui/v014-p1-s2-master-home-route-existence-checks-implementation.md" "This slice continues v014 Phase 1 smoke-check updates."
CheckText "docs/ui/v014-p1-s2-master-home-route-existence-checks-implementation.md" "Total route/file target count: 73."
CheckText "docs/evidence/v014-p1-s2-route-existence-checks-implementation-ledger.md" "Route/file existence checks implemented in aggregate smoke checker: true."
CheckText "docs/evidence/v014-p1-s2-route-existence-checks-implementation-ledger.md" "Total route/file check target count: 73."
CheckText "docs/reviews/v014-p1-s2-route-existence-checks-implementation.md" "v014-p1-s1 is recorded as owner-approved."
CheckText "docs/smoke/v014-p1-s2-route-existence-checks-implementation-check.md" "Run .\scripts/master_system_v014_p1_s2_check.cmd and expect RESULT: PASS."
CheckText "docs/progress/v014-p1-s2-evidence.md" "Current checker command: .\scripts/master_system_v014_p1_s2_check.cmd"
CheckText "docs/acceptance-tests/v014-p1-s2.md" "Slice: v014-p1-s2 - Add route existence checks"
CheckText "docs/dev-prompts/v014-p1-s2.md" "Add route existence checks after v014-p1-s1 owner approval."
CheckText "docs/releases/v0.1.0-notes.md" "## v014-p1-s2 - Add route existence checks"
CheckText "README.md" "## v014-p1-s2 Current State"
CheckText "full-roadmap.md" "## v014-p1-s2 - Add route existence checks"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v014_p1_s1_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v014_p1_s2_route_existence_checks_added": true'
CheckJsonText "full-roadmap.json" '"route_existence_checks_implemented_v014_p1_s2": true'
CheckJsonText "full-roadmap.json" '"static_route_html_check_target_count_v014_p1_s2": 31'
CheckJsonText "full-roadmap.json" '"route_contract_check_target_count_v014_p1_s2": 42'
CheckJsonText "full-roadmap.json" '"route_file_check_target_count_v014_p1_s2": 73'
CheckJsonText "full-roadmap.json" '"v014_p1_s2_manifest": "Manifest json/v014-p1-s2-manifest.json"'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built_v014_p1_s2": false'
CheckJsonText "full-roadmap.json" '"route_crawler_built_v014_p1_s2": false'
CheckJsonText "Manifest json/v014-p1-s2-manifest.json" '"route_existence_checks_implemented": true'
CheckJsonText "Manifest json/v014-p1-s2-manifest.json" '"route_file_check_target_count": 73'
CheckJsonText "Manifest json/v014-p1-s2-manifest.json" '"live_checker_runner_built": false'
CheckText "docs/patches/v014-p1-s2-patch-readme.md" "No live checker runner, UI-triggered checker, route crawler"

Write-Host ""
Write-Host "v014-p1-s2 route/file target CheckPath assertions"
CheckPath "apps/master-system/web/routes/master/ai/approval-gate/index.html"
CheckPath "apps/master-system/web/routes/master/ai/index.html"
CheckPath "apps/master-system/web/routes/master/ai/memory/index.html"
CheckPath "apps/master-system/web/routes/master/ai/proposals/index.html"
CheckPath "apps/master-system/web/routes/master/ai/review-queue/index.html"
CheckPath "apps/master-system/web/routes/master/apps/index.html"
CheckPath "apps/master-system/web/routes/master/audit/index.html"
CheckPath "apps/master-system/web/routes/master/backups/index.html"
CheckPath "apps/master-system/web/routes/master/control/index.html"
CheckPath "apps/master-system/web/routes/master/dashboard/index.html"
CheckPath "apps/master-system/web/routes/master/dev/blockers/index.html"
CheckPath "apps/master-system/web/routes/master/dev/bugs/index.html"
CheckPath "apps/master-system/web/routes/master/dev/cycles/index.html"
CheckPath "apps/master-system/web/routes/master/dev/deferred/index.html"
CheckPath "apps/master-system/web/routes/master/dev/evidence/index.html"
CheckPath "apps/master-system/web/routes/master/dev/focus/index.html"
CheckPath "apps/master-system/web/routes/master/dev/index.html"
CheckPath "apps/master-system/web/routes/master/dev/modules/index.html"
CheckPath "apps/master-system/web/routes/master/dev/prompts/index.html"
CheckPath "apps/master-system/web/routes/master/environments/index.html"
CheckPath "apps/master-system/web/routes/master/index.html"
CheckPath "apps/master-system/web/routes/master/lab/index.html"
CheckPath "apps/master-system/web/routes/master/lab/results/index.html"
CheckPath "apps/master-system/web/routes/master/lab/tests/index.html"
CheckPath "apps/master-system/web/routes/master/lab/visualizer/index.html"
CheckPath "apps/master-system/web/routes/master/local-model/index.html"
CheckPath "apps/master-system/web/routes/master/migrations/index.html"
CheckPath "apps/master-system/web/routes/master/releases/index.html"
CheckPath "apps/master-system/web/routes/master/restores/index.html"
CheckPath "apps/master-system/web/routes/master/settings/index.html"
CheckPath "apps/master-system/web/routes/master/updates/index.html"
CheckPath "apps/master-system/route-contracts/ai-approval-gate-route.json"
CheckPath "apps/master-system/route-contracts/ai-handoff-boundary.json"
CheckPath "apps/master-system/route-contracts/ai-lab-edge-api-routes.json"
CheckPath "apps/master-system/route-contracts/ai-review-queue-route.json"
CheckPath "apps/master-system/route-contracts/apps-route.json"
CheckPath "apps/master-system/route-contracts/audit-route.json"
CheckPath "apps/master-system/route-contracts/backups-route.json"
CheckPath "apps/master-system/route-contracts/blockers-route.json"
CheckPath "apps/master-system/route-contracts/bugs-route.json"
CheckPath "apps/master-system/route-contracts/control-route.json"
CheckPath "apps/master-system/route-contracts/cycles-route.json"
CheckPath "apps/master-system/route-contracts/dashboard-route.json"
CheckPath "apps/master-system/route-contracts/deferred-route.json"
CheckPath "apps/master-system/route-contracts/dev-console-api-routes.json"
CheckPath "apps/master-system/route-contracts/dev-route.json"
CheckPath "apps/master-system/route-contracts/do-not-touch-yet-structure.json"
CheckPath "apps/master-system/route-contracts/environments-route.json"
CheckPath "apps/master-system/route-contracts/evidence-route.json"
CheckPath "apps/master-system/route-contracts/focus-route.json"
CheckPath "apps/master-system/route-contracts/health-api-route.json"
CheckPath "apps/master-system/route-contracts/lab-ai-isolation-rules.json"
CheckPath "apps/master-system/route-contracts/lab-ai-results-route.json"
CheckPath "apps/master-system/route-contracts/lab-ai-route.json"
CheckPath "apps/master-system/route-contracts/lab-ai-tests-route.json"
CheckPath "apps/master-system/route-contracts/lab-ai-visualizer-route.json"
CheckPath "apps/master-system/route-contracts/local-model-boundary-route.json"
CheckPath "apps/master-system/route-contracts/master-ai-memory-route.json"
CheckPath "apps/master-system/route-contracts/master-ai-proposals-route.json"
CheckPath "apps/master-system/route-contracts/master-ai-route.json"
CheckPath "apps/master-system/route-contracts/master-ai-safety-rules.json"
CheckPath "apps/master-system/route-contracts/master-console-api-routes.json"
CheckPath "apps/master-system/route-contracts/master-route.json"
CheckPath "apps/master-system/route-contracts/master-status-api-route.json"
CheckPath "apps/master-system/route-contracts/migrations-route.json"
CheckPath "apps/master-system/route-contracts/modules-route.json"
CheckPath "apps/master-system/route-contracts/private-access-policy.json"
CheckPath "apps/master-system/route-contracts/prompts-route.json"
CheckPath "apps/master-system/route-contracts/push-updates-policy.json"
CheckPath "apps/master-system/route-contracts/releases-route.json"
CheckPath "apps/master-system/route-contracts/restores-route.json"
CheckPath "apps/master-system/route-contracts/settings-route.json"
CheckPath "apps/master-system/route-contracts/updates-route.json"


Write-Host ""
Write-Host "v014-p1-s3 implemented required README/foundation text targets"
CheckPath "docs/ui/v014-p1-s3-master-home-required-text-checks-implementation.md"
CheckPath "docs/evidence/v014-p1-s3-required-text-checks-implementation-ledger.md"
CheckPath "docs/reviews/v014-p1-s3-required-text-checks-implementation.md"
CheckPath "docs/smoke/v014-p1-s3-required-text-checks-implementation-check.md"
CheckPath "docs/progress/v014-p1-s3-evidence.md"
CheckPath "docs/acceptance-tests/v014-p1-s3.md"
CheckPath "docs/dev-prompts/v014-p1-s3.md"
CheckPath "docs/patches/v014-p1-s3-patch-readme.md"
CheckPath "docs/ui/v014-p1-s3-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json/v014-p1-s3-manifest.json"
CheckPath "scripts/master_system_v014_p1_s3_check.cmd"
CheckPath "scripts/master_system_v014_p1_s3_check.ps1"
CheckNotPath "v014-p1-s3-manifest.json"
CheckJsonValid "Manifest json/v014-p1-s3-manifest.json"
CheckText "apps/master-system/web/routes/master/index.html" "v014 Phase 1 required text checks"
CheckText "apps/master-system/web/routes/master/index.html" "15 README text anchors are asserted with CheckText checks."
CheckText "apps/master-system/web/routes/master/index.html" "9 foundation text anchors are asserted with CheckText checks."
CheckText "docs/ui/v014-p1-s3-master-home-required-text-checks-implementation.md" "This slice continues v014 Phase 1 smoke-check updates."
CheckText "docs/ui/v014-p1-s3-master-home-required-text-checks-implementation.md" "Total required text target count: 24."
CheckText "docs/ui/v014-p1-s3-master-home-required-text-checks-implementation.md" "Current-state anchors updated to v014-p1-s3 and v014-p1-s4 - Add JSON validity checks."
CheckText "docs/evidence/v014-p1-s3-required-text-checks-implementation-ledger.md" "Required text checks implemented in aggregate smoke checker: true."
CheckText "docs/evidence/v014-p1-s3-required-text-checks-implementation-ledger.md" "Total required text check target count: 24."
CheckText "docs/reviews/v014-p1-s3-required-text-checks-implementation.md" "v014-p1-s2 is recorded as owner-approved."
CheckText "docs/smoke/v014-p1-s3-required-text-checks-implementation-check.md" "Run .\scripts/master_system_v014_p1_s3_check.cmd and expect RESULT: PASS."
CheckText "docs/progress/v014-p1-s3-evidence.md" "Current checker command: .\scripts/master_system_v014_p1_s3_check.cmd"
CheckText "docs/acceptance-tests/v014-p1-s3.md" "Slice: v014-p1-s3 - Add required text checks"
CheckText "docs/dev-prompts/v014-p1-s3.md" "Add required text checks after v014-p1-s2 owner approval."
CheckText "docs/releases/v0.1.0-notes.md" "## v014-p1-s3 - Add required text checks"
CheckText "README.md" "## v014-p1-s3 Current State"
CheckText "full-roadmap.md" "## v014-p1-s3 - Add required text checks"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v014_p1_s2_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v014_p1_s3_required_text_checks_added": true'
CheckJsonText "full-roadmap.json" '"required_text_checks_implemented_v014_p1_s3": true'
CheckJsonText "full-roadmap.json" '"readme_anchor_check_target_count_v014_p1_s3": 15'
CheckJsonText "full-roadmap.json" '"foundation_anchor_check_target_count_v014_p1_s3": 9'
CheckJsonText "full-roadmap.json" '"required_text_check_target_count_v014_p1_s3": 24'
CheckJsonText "full-roadmap.json" '"v014_p1_s3_manifest": "Manifest json/v014-p1-s3-manifest.json"'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built_v014_p1_s3": false'
CheckJsonText "full-roadmap.json" '"readme_parser_built_v014_p1_s3": false'
CheckJsonText "Manifest json/v014-p1-s3-manifest.json" '"required_text_checks_implemented": true'
CheckJsonText "Manifest json/v014-p1-s3-manifest.json" '"required_text_check_target_count": 24'
CheckJsonText "Manifest json/v014-p1-s3-manifest.json" '"live_checker_runner_built": false'
CheckText "docs/patches/v014-p1-s3-patch-readme.md" "No live checker runner, UI-triggered checker, README parser"

Write-Host ""
Write-Host "v014-p1-s3 required README anchor CheckText assertions"
CheckText "README.md" "# Master System"
CheckText "README.md" "MY EYES ONLY owner/developer system for the Market Manager Platform."
CheckText "README.md" "Master System is Thor's private command-and-review system for the Market Manager Platform."
CheckText "README.md" "Master System is platform-level, not Roadside-only"
CheckText "README.md" "Roadside Market Manager is not the whole platform"
CheckText "README.md" "v0.1.0 is not released in this slice"
CheckText "README.md" "The current foundation does not contain a runtime server"
CheckText "README.md" "Market Manager Platform is the overall platform family."
CheckText "README.md" "Roadside Market Manager is the first app inside the Market Manager Platform."
CheckText "README.md" "Master System is the private owner/developer-only system above individual apps."
CheckText "README.md" "static/read-only/no-live-data planning and scaffold-boundary work only"
CheckText "README.md" "Version track: v014 / v0.1.4"
CheckText "README.md" "Current phase: v014-p1 - Smoke check updates"
CheckText "README.md" "Current slice: v014-p1-s9"
CheckText "README.md" "Next planned slice: v014-p2-s1 - Run smoke check"

Write-Host ""
Write-Host "v014-p1-s3 required foundation anchor CheckText assertions"
CheckText "README.md" "Master System is platform-level, not Roadside-only"
CheckText "README.md" "Roadside Market Manager is not the whole platform"
CheckText "README.md" "Master System is Thor's private owner/developer-only command system for the Market Manager Platform"
CheckText "README.md" "v0.1.0 is not released in this slice"
CheckText "README.md" "The current foundation does not contain a runtime server"
CheckText "README.md" "The current foundation does not contain an API listener"
CheckText "README.md" "The current foundation does not contain AI execution"
CheckText "README.md" "Passing checks alone does not approve work"
CheckText "README.md" "The next phase does not begin automatically"


Write-Host ""
Write-Host "v014-p1-s4 implemented JSON validity checks"
CheckPath "docs\ui\v014-p1-s4-master-home-json-validity-checks-implementation.md"
CheckPath "docs\evidence\v014-p1-s4-json-validity-checks-implementation-ledger.md"
CheckPath "docs\reviews\v014-p1-s4-json-validity-checks-implementation.md"
CheckPath "docs\smoke\v014-p1-s4-json-validity-checks-implementation-check.md"
CheckPath "docs\progress\v014-p1-s4-evidence.md"
CheckPath "docs\acceptance-tests\v014-p1-s4.md"
CheckPath "docs\dev-prompts\v014-p1-s4.md"
CheckPath "docs\patches\v014-p1-s4-patch-readme.md"
CheckPath "docs\ui\v014-p1-s4-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json\v014-p1-s4-manifest.json"
CheckPath "scripts\master_system_v014_p1_s4_check.cmd"
CheckPath "scripts\master_system_v014_p1_s4_check.ps1"
CheckNotPath "v014-p1-s4-manifest.json"
CheckJsonValid "Manifest json\v014-p1-s4-manifest.json"
CheckText "apps\master-system\web\routes\master\index.html" "v014 Phase 1 JSON validity checks"
CheckText "apps\master-system\web\routes\master\index.html" "v014-p1-s4 implements JSON validity checks for owner review."
CheckText "docs\ui\v014-p1-s4-master-home-json-validity-checks-implementation.md" "This slice continues v014 Phase 1 smoke-check updates."
CheckText "docs\ui\v014-p1-s4-master-home-json-validity-checks-implementation.md" "JSON validity target count: 278."
CheckText "docs\evidence\v014-p1-s4-json-validity-checks-implementation-ledger.md" "JSON validity checks implemented in aggregate smoke checker: true."
CheckText "docs\evidence\v014-p1-s4-json-validity-checks-implementation-ledger.md" "JSON validity target count: 278."
CheckText "docs\reviews\v014-p1-s4-json-validity-checks-implementation.md" "v014-p1-s3 is recorded as owner-approved."
CheckText "docs\smoke\v014-p1-s4-json-validity-checks-implementation-check.md" "Run .\scripts\master_system_v014_p1_s4_check.cmd and expect RESULT: PASS."
CheckText "docs\progress\v014-p1-s4-evidence.md" "Current checker command: .\scripts\master_system_v014_p1_s4_check.cmd"
CheckText "docs\acceptance-tests\v014-p1-s4.md" "Slice: v014-p1-s4 - Add JSON validity checks"
CheckText "docs\dev-prompts\v014-p1-s4.md" "Add JSON validity checks after v014-p1-s3 owner approval."
CheckText "docs\releases\v0.1.0-notes.md" "## v014-p1-s4 - Add JSON validity checks"
CheckText "README.md" "## v014-p1-s4 Current State"
CheckText "full-roadmap.md" "## v014-p1-s4 - Add JSON validity checks"
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v014_p1_s3_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v014_p1_s4_json_validity_checks_added": true'
CheckJsonText "full-roadmap.json" '"json_validity_checks_implemented_v014_p1_s4": true'
CheckJsonText "full-roadmap.json" '"json_validity_target_count_v014_p1_s4": 278'
CheckJsonText "full-roadmap.json" '"v014_p1_s4_manifest": "Manifest json/v014-p1-s4-manifest.json"'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built_v014_p1_s4": false'
CheckJsonText "full-roadmap.json" '"runtime_json_rewrite_built_v014_p1_s4": false'
CheckJsonText "Manifest json\v014-p1-s4-manifest.json" '"json_validity_checks_implemented": true'
CheckJsonText "Manifest json\v014-p1-s4-manifest.json" '"json_validity_target_count": 278'
CheckJsonText "Manifest json\v014-p1-s4-manifest.json" '"runtime_json_rewrite_built": false'
CheckText "docs\patches\v014-p1-s4-patch-readme.md" "No live checker runner, UI-triggered checker, route crawler"

Write-Host ""
Write-Host "v014-p1-s4 static JSON validity target assertions"
CheckJsonValid "CLEANUP\changed-files-v012-p2-s10.json"
CheckJsonValid "CLEANUP\changed-files-v012-p2-s11.json"
CheckJsonValid "CLEANUP\changed-files-v012-p2-s12.json"
CheckJsonValid "CLEANUP\changed-files-v012-p2-s13.json"
CheckJsonValid "CLEANUP\changed-files-v013-p0-s4-fix1.json"
CheckJsonValid "CLEANUP\changed-files-v013-p0-s6.json"
CheckJsonValid "CLEANUP\changed-files-v013-p0-s7.json"
CheckJsonValid "CLEANUP\changed-files-v013-p0-s8.json"
CheckJsonValid "CLEANUP\changed-files-v013-p1-s1-fix1.json"
CheckJsonValid "CLEANUP\changed-files-v013-p1-s10.json"
CheckJsonValid "CLEANUP\changed-files-v013-p1-s12.json"
CheckJsonValid "CLEANUP\changed-files-v013-p1-s2-fix1.json"
CheckJsonValid "CLEANUP\changed-files-v013-p1-s2.json"
CheckJsonValid "CLEANUP\changed-files-v013-p1-s3-fix1.json"
CheckJsonValid "CLEANUP\changed-files-v013-p1-s3.json"
CheckJsonValid "CLEANUP\changed-files-v013-p1-s4.json"
CheckJsonValid "CLEANUP\changed-files-v013-p1-s5.json"
CheckJsonValid "CLEANUP\changed-files-v013-p1-s6.json"
CheckJsonValid "CLEANUP\changed-files-v013-p1-s8.json"
CheckJsonValid "CLEANUP\changed-files-v013-p1-s9.json"
CheckJsonValid "CLEANUP\changed-files-v013-p2-s1.json"
CheckJsonValid "CLEANUP\changed-files-v013-p2-s2.json"
CheckJsonValid "CLEANUP\changed-files-v013-p2-s3.json"
CheckJsonValid "CLEANUP\changed-files-v013-p2-s4.json"
CheckJsonValid "CLEANUP\changed-files-v013-p3-s2.json"
CheckJsonValid "CLEANUP\changed-files-v013-p3-s3.json"
CheckJsonValid "CLEANUP\changed-files-v013-p3-s4.json"
CheckJsonValid "CLEANUP\changed-files-v013-p3-s5.json"
CheckJsonValid "CLEANUP\changed-files-v013-p3-s6.json"
CheckJsonValid "CLEANUP\changed-files-v013-p3-s7.json"
CheckJsonValid "CLEANUP\changed-files-v013-p3-s8.json"
CheckJsonValid "CLEANUP\changed-files-v014-p0-s1.json"
CheckJsonValid "CLEANUP\changed-files-v014-p0-s2.json"
CheckJsonValid "CLEANUP\changed-files-v014-p0-s3.json"
CheckJsonValid "CLEANUP\changed-files-v014-p0-s4.json"
CheckJsonValid "CLEANUP\changed-files-v014-p0-s5.json"
CheckJsonValid "CLEANUP\changed-files-v014-p0-s6.json"
CheckJsonValid "CLEANUP\changed-files-v014-p0-s7.json"
CheckJsonValid "CLEANUP\changed-files-v014-p1-s1-fix1.json"
CheckJsonValid "CLEANUP\changed-files-v014-p1-s1.json"
CheckJsonValid "CLEANUP\changed-files-v014-p1-s2.json"
CheckJsonValid "CLEANUP\changed-files-v014-p1-s3.json"
CheckJsonValid "CLEANUP\changed-files-v014-p1-s4.json"
CheckJsonValid "Manifest json\v010-p0-s1-fix1-manifest.json"
CheckJsonValid "Manifest json\v010-p0-s1-manifest.json"
CheckJsonValid "Manifest json\v010-p0-s2-manifest.json"
CheckJsonValid "Manifest json\v010-p0-s3-manifest.json"
CheckJsonValid "Manifest json\v010-p0-s4-manifest.json"
CheckJsonValid "Manifest json\v010-p0-s5-manifest.json"
CheckJsonValid "Manifest json\v010-p0-s6-manifest.json"
CheckJsonValid "Manifest json\v010-p1-s1-fix1-manifest.json"
CheckJsonValid "Manifest json\v010-p1-s1-manifest.json"
CheckJsonValid "Manifest json\v010-p1-s2-manifest.json"
CheckJsonValid "Manifest json\v010-p1-s3-manifest.json"
CheckJsonValid "Manifest json\v010-p1-s4-manifest.json"
CheckJsonValid "Manifest json\v010-p1-s5-manifest.json"
CheckJsonValid "Manifest json\v010-p1-s6-fix1-manifest.json"
CheckJsonValid "Manifest json\v010-p1-s6-manifest.json"
CheckJsonValid "Manifest json\v010-p2-s1-manifest.json"
CheckJsonValid "Manifest json\v010-p2-s2-manifest.json"
CheckJsonValid "Manifest json\v010-p2-s3-manifest.json"
CheckJsonValid "Manifest json\v010-p2-s4-manifest.json"
CheckJsonValid "Manifest json\v010-p2-s5-manifest.json"
CheckJsonValid "Manifest json\v010-p2-s6-manifest.json"
CheckJsonValid "Manifest json\v010-p3-s1-manifest.json"
CheckJsonValid "Manifest json\v010-p3-s2-manifest.json"
CheckJsonValid "Manifest json\v010-p3-s3-fix1-manifest.json"
CheckJsonValid "Manifest json\v010-p3-s3-manifest.json"
CheckJsonValid "Manifest json\v010-p3-s4-manifest.json"
CheckJsonValid "Manifest json\v010-p3-s5-manifest.json"
CheckJsonValid "Manifest json\v010-p3-s6-manifest.json"
CheckJsonValid "Manifest json\v010-p4-s1-fix1-manifest.json"
CheckJsonValid "Manifest json\v010-p4-s1-manifest.json"
CheckJsonValid "Manifest json\v010-p4-s2-manifest.json"
CheckJsonValid "Manifest json\v010-p4-s3-manifest.json"
CheckJsonValid "Manifest json\v010-p4-s4-manifest.json"
CheckJsonValid "Manifest json\v010-p4-s5-manifest.json"
CheckJsonValid "Manifest json\v010-p4-s6-manifest.json"
CheckJsonValid "Manifest json\v010-p4-s7-manifest.json"
CheckJsonValid "Manifest json\v010-p4-s8-manifest.json"
CheckJsonValid "Manifest json\v010-p4-s9-fix1-manifest.json"
CheckJsonValid "Manifest json\v010-p4-s9-manifest.json"
CheckJsonValid "Manifest json\v010-p5-s1-manifest.json"
CheckJsonValid "Manifest json\v010-p5-s2-manifest.json"
CheckJsonValid "Manifest json\v010-p5-s3-manifest.json"
CheckJsonValid "Manifest json\v010-p5-s4-manifest.json"
CheckJsonValid "Manifest json\v010-p5-s5-manifest.json"
CheckJsonValid "Manifest json\v010-p5-s6-fix1-manifest.json"
CheckJsonValid "Manifest json\v010-p5-s6-fix2-manifest.json"
CheckJsonValid "Manifest json\v010-p5-s6-manifest.json"
CheckJsonValid "Manifest json\v010-p6-s1-manifest.json"
CheckJsonValid "Manifest json\v010-p6-s2-manifest.json"
CheckJsonValid "Manifest json\v010-p6-s3-manifest.json"
CheckJsonValid "Manifest json\v010-p6-s4-manifest.json"
CheckJsonValid "Manifest json\v010-p6-s5-manifest.json"
CheckJsonValid "Manifest json\v010-p6-s6-manifest.json"
CheckJsonValid "Manifest json\v010-p7-s1-fix1-manifest.json"
CheckJsonValid "Manifest json\v010-p7-s1-manifest.json"
CheckJsonValid "Manifest json\v010-p7-s2-manifest.json"
CheckJsonValid "Manifest json\v010-p7-s3-manifest.json"
CheckJsonValid "Manifest json\v010-p7-s4-manifest.json"
CheckJsonValid "Manifest json\v010-p7-s5-manifest.json"
CheckJsonValid "Manifest json\v010-p7-s6-manifest.json"
CheckJsonValid "Manifest json\v011-p0-s1-manifest.json"
CheckJsonValid "Manifest json\v011-p0-s2-manifest.json"
CheckJsonValid "Manifest json\v011-p0-s3-manifest.json"
CheckJsonValid "Manifest json\v011-p0-s4-manifest.json"
CheckJsonValid "Manifest json\v011-p0-s5-manifest.json"
CheckJsonValid "Manifest json\v011-p1-s1-manifest.json"
CheckJsonValid "Manifest json\v011-p1-s2-manifest.json"
CheckJsonValid "Manifest json\v011-p1-s3-manifest.json"
CheckJsonValid "Manifest json\v011-p1-s4-manifest.json"
CheckJsonValid "Manifest json\v011-p1-s5-manifest.json"
CheckJsonValid "Manifest json\v011-p1-s6-manifest.json"
CheckJsonValid "Manifest json\v011-p2-s1-manifest.json"
CheckJsonValid "Manifest json\v011-p2-s2-manifest.json"
CheckJsonValid "Manifest json\v011-p2-s3-manifest.json"
CheckJsonValid "Manifest json\v011-p2-s4-manifest.json"
CheckJsonValid "Manifest json\v011-p2-s5-manifest.json"
CheckJsonValid "Manifest json\v011-p2-s6-manifest.json"
CheckJsonValid "Manifest json\v012-p0-s1-fix1-manifest.json"
CheckJsonValid "Manifest json\v012-p0-s1-manifest.json"
CheckJsonValid "Manifest json\v012-p0-s2-manifest.json"
CheckJsonValid "Manifest json\v012-p0-s3-manifest.json"
CheckJsonValid "Manifest json\v012-p0-s4-manifest.json"
CheckJsonValid "Manifest json\v012-p0-s5-manifest.json"
CheckJsonValid "Manifest json\v012-p0-s6-manifest.json"
CheckJsonValid "Manifest json\v012-p1-s1-manifest.json"
CheckJsonValid "Manifest json\v012-p1-s2-manifest.json"
CheckJsonValid "Manifest json\v012-p1-s3-manifest.json"
CheckJsonValid "Manifest json\v012-p1-s4-manifest.json"
CheckJsonValid "Manifest json\v012-p1-s5-manifest.json"
CheckJsonValid "Manifest json\v012-p1-s6-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s1-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s10-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s11-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s12-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s13-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s14-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s2-fix1-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s2-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s3-fix1-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s3-fix2-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s3-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s4-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s5-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s6-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s7-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s8-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s9-fix1-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s9-fix2-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s9-fix3-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s9-fix4-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s9-fix5-manifest.json"
CheckJsonValid "Manifest json\v012-p2-s9-manifest.json"
CheckJsonValid "Manifest json\v013-p0-s1-manifest.json"
CheckJsonValid "Manifest json\v013-p0-s10-manifest.json"
CheckJsonValid "Manifest json\v013-p0-s11-manifest.json"
CheckJsonValid "Manifest json\v013-p0-s12-manifest.json"
CheckJsonValid "Manifest json\v013-p0-s2-manifest.json"
CheckJsonValid "Manifest json\v013-p0-s3-manifest.json"
CheckJsonValid "Manifest json\v013-p0-s4-fix1-manifest.json"
CheckJsonValid "Manifest json\v013-p0-s4-manifest.json"
CheckJsonValid "Manifest json\v013-p0-s5-manifest.json"
CheckJsonValid "Manifest json\v013-p0-s6-manifest.json"
CheckJsonValid "Manifest json\v013-p0-s7-manifest.json"
CheckJsonValid "Manifest json\v013-p0-s8-manifest.json"
CheckJsonValid "Manifest json\v013-p0-s9-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s1-fix1-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s1-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s10-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s11-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s12-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s2-fix1-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s2-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s3-fix1-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s3-fix2-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s3-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s4-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s5-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s6-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s7-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s8-manifest.json"
CheckJsonValid "Manifest json\v013-p1-s9-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s1-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s2-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s3-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s4-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s5-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s6-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s7-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s8-manifest.json"
CheckJsonValid "Manifest json\v013-p2-s9-manifest.json"
CheckJsonValid "Manifest json\v013-p3-s1-manifest.json"
CheckJsonValid "Manifest json\v013-p3-s2-manifest.json"
CheckJsonValid "Manifest json\v013-p3-s3-manifest.json"
CheckJsonValid "Manifest json\v013-p3-s4-manifest.json"
CheckJsonValid "Manifest json\v013-p3-s5-manifest.json"
CheckJsonValid "Manifest json\v013-p3-s6-manifest.json"
CheckJsonValid "Manifest json\v013-p3-s7-manifest.json"
CheckJsonValid "Manifest json\v013-p3-s8-manifest.json"
CheckJsonValid "Manifest json\v014-p0-s1-manifest.json"
CheckJsonValid "Manifest json\v014-p0-s2-manifest.json"
CheckJsonValid "Manifest json\v014-p0-s3-manifest.json"
CheckJsonValid "Manifest json\v014-p0-s4-manifest.json"
CheckJsonValid "Manifest json\v014-p0-s5-manifest.json"
CheckJsonValid "Manifest json\v014-p0-s6-manifest.json"
CheckJsonValid "Manifest json\v014-p0-s7-manifest.json"
CheckJsonValid "Manifest json\v014-p1-s1-fix1-manifest.json"
CheckJsonValid "Manifest json\v014-p1-s1-manifest.json"
CheckJsonValid "Manifest json\v014-p1-s2-manifest.json"
CheckJsonValid "Manifest json\v014-p1-s3-manifest.json"
CheckJsonValid "Manifest json\v014-p1-s4-manifest.json"
CheckJsonValid "apps\master-system\api\routes\health\response.json"
CheckJsonValid "apps\master-system\api\routes\master\ai\response.json"
CheckJsonValid "apps\master-system\api\routes\master\ai\status\response.json"
CheckJsonValid "apps\master-system\api\routes\master\console\actions\response.json"
CheckJsonValid "apps\master-system\api\routes\master\console\response.json"
CheckJsonValid "apps\master-system\api\routes\master\console\status\response.json"
CheckJsonValid "apps\master-system\api\routes\master\dev\evidence\response.json"
CheckJsonValid "apps\master-system\api\routes\master\dev\response.json"
CheckJsonValid "apps\master-system\api\routes\master\dev\roadmap\response.json"
CheckJsonValid "apps\master-system\api\routes\master\dev\status\response.json"
CheckJsonValid "apps\master-system\api\routes\master\edge\response.json"
CheckJsonValid "apps\master-system\api\routes\master\edge\status\response.json"
CheckJsonValid "apps\master-system\api\routes\master\lab\response.json"
CheckJsonValid "apps\master-system\api\routes\master\lab\status\response.json"
CheckJsonValid "apps\master-system\api\routes\master\status\response.json"
CheckJsonValid "apps\master-system\dev-data\ai-handoff-boundary.json"
CheckJsonValid "apps\master-system\dev-data\ai-review-queue.json"
CheckJsonValid "apps\master-system\dev-data\do-not-touch-yet.json"
CheckJsonValid "apps\master-system\route-contracts\ai-approval-gate-route.json"
CheckJsonValid "apps\master-system\route-contracts\ai-handoff-boundary.json"
CheckJsonValid "apps\master-system\route-contracts\ai-lab-edge-api-routes.json"
CheckJsonValid "apps\master-system\route-contracts\ai-review-queue-route.json"
CheckJsonValid "apps\master-system\route-contracts\apps-route.json"
CheckJsonValid "apps\master-system\route-contracts\audit-route.json"
CheckJsonValid "apps\master-system\route-contracts\backups-route.json"
CheckJsonValid "apps\master-system\route-contracts\blockers-route.json"
CheckJsonValid "apps\master-system\route-contracts\bugs-route.json"
CheckJsonValid "apps\master-system\route-contracts\control-route.json"
CheckJsonValid "apps\master-system\route-contracts\cycles-route.json"
CheckJsonValid "apps\master-system\route-contracts\dashboard-route.json"
CheckJsonValid "apps\master-system\route-contracts\deferred-route.json"
CheckJsonValid "apps\master-system\route-contracts\dev-console-api-routes.json"
CheckJsonValid "apps\master-system\route-contracts\dev-route.json"
CheckJsonValid "apps\master-system\route-contracts\do-not-touch-yet-structure.json"
CheckJsonValid "apps\master-system\route-contracts\environments-route.json"
CheckJsonValid "apps\master-system\route-contracts\evidence-route.json"
CheckJsonValid "apps\master-system\route-contracts\focus-route.json"
CheckJsonValid "apps\master-system\route-contracts\health-api-route.json"
CheckJsonValid "apps\master-system\route-contracts\lab-ai-isolation-rules.json"
CheckJsonValid "apps\master-system\route-contracts\lab-ai-results-route.json"
CheckJsonValid "apps\master-system\route-contracts\lab-ai-route.json"
CheckJsonValid "apps\master-system\route-contracts\lab-ai-tests-route.json"
CheckJsonValid "apps\master-system\route-contracts\lab-ai-visualizer-route.json"
CheckJsonValid "apps\master-system\route-contracts\local-model-boundary-route.json"
CheckJsonValid "apps\master-system\route-contracts\master-ai-memory-route.json"
CheckJsonValid "apps\master-system\route-contracts\master-ai-proposals-route.json"
CheckJsonValid "apps\master-system\route-contracts\master-ai-route.json"
CheckJsonValid "apps\master-system\route-contracts\master-ai-safety-rules.json"
CheckJsonValid "apps\master-system\route-contracts\master-console-api-routes.json"
CheckJsonValid "apps\master-system\route-contracts\master-route.json"
CheckJsonValid "apps\master-system\route-contracts\master-status-api-route.json"
CheckJsonValid "apps\master-system\route-contracts\migrations-route.json"
CheckJsonValid "apps\master-system\route-contracts\modules-route.json"
CheckJsonValid "apps\master-system\route-contracts\private-access-policy.json"
CheckJsonValid "apps\master-system\route-contracts\prompts-route.json"
CheckJsonValid "apps\master-system\route-contracts\push-updates-policy.json"
CheckJsonValid "apps\master-system\route-contracts\releases-route.json"
CheckJsonValid "apps\master-system\route-contracts\restores-route.json"
CheckJsonValid "apps\master-system\route-contracts\settings-route.json"
CheckJsonValid "apps\master-system\route-contracts\updates-route.json"
CheckJsonValid "apps\master-system\web\fixtures\v012-p2-s6-master-home-cards.json"
CheckJsonValid "apps\master-system\web\route-contracts\master-route-normalization-gaps.json"
CheckJsonValid "apps\master-system\web\route-contracts\master-route-normalization.json"
CheckJsonValid "docs\planning\missing-deferred-v0.2-plus.json"
CheckJsonValid "full-roadmap.json"

Write-Host "v014-p1-s5 implemented roadmap expansion checks"
CheckPath "docs\ui\v014-p1-s5-master-home-roadmap-expansion-checks-implementation.md"
CheckPath "docs\evidence\v014-p1-s5-roadmap-expansion-checks-implementation-ledger.md"
CheckPath "docs\reviews\v014-p1-s5-roadmap-expansion-checks-implementation.md"
CheckPath "docs\smoke\v014-p1-s5-roadmap-expansion-checks-implementation-check.md"
CheckPath "docs\progress\v014-p1-s5-evidence.md"
CheckPath "docs\acceptance-tests\v014-p1-s5.md"
CheckPath "docs\dev-prompts\v014-p1-s5.md"
CheckPath "docs\patches\v014-p1-s5-patch-readme.md"
CheckPath "docs\ui\v014-p1-s5-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json\v014-p1-s5-manifest.json"
CheckPath "scripts\master_system_v014_p1_s5_check.cmd"
CheckPath "scripts\master_system_v014_p1_s5_check.ps1"
CheckNotPath "v014-p1-s5-manifest.json"
CheckJsonValid "Manifest json\v014-p1-s5-manifest.json"
CheckJsonValid "CLEANUP\changed-files-v014-p1-s5.json"
CheckText "apps\master-system\web\routes\master\index.html" "v014-p1-s5 implements roadmap expansion checks for owner review."
CheckText "docs\ui\v014-p1-s5-master-home-roadmap-expansion-checks-implementation.md" "This slice continues v014 Phase 1 smoke-check updates."
CheckText "docs\ui\v014-p1-s5-master-home-roadmap-expansion-checks-implementation.md" "Roadmap expansion target count: 20."
CheckText "docs\evidence\v014-p1-s5-roadmap-expansion-checks-implementation-ledger.md" "Roadmap expansion checks implemented in aggregate smoke checker: true."
CheckText "docs\evidence\v014-p1-s5-roadmap-expansion-checks-implementation-ledger.md" "Roadmap expansion target count: 20."
CheckText "docs\reviews\v014-p1-s5-roadmap-expansion-checks-implementation.md" "v014-p1-s4 is recorded as owner-approved."
CheckText "docs\smoke\v014-p1-s5-roadmap-expansion-checks-implementation-check.md" "Run .\scripts\master_system_v014_p1_s5_check.cmd and expect RESULT: PASS."
CheckText "docs\progress\v014-p1-s5-evidence.md" "Current checker command: .\scripts\master_system_v014_p1_s5_check.cmd"
CheckText "docs\acceptance-tests\v014-p1-s5.md" "Slice: v014-p1-s5 - Add roadmap expansion checks"
CheckText "docs\dev-prompts\v014-p1-s5.md" "Add roadmap expansion checks after v014-p1-s4 owner approval."
CheckText "docs\releases\v0.1.0-notes.md" "## v014-p1-s5 - Add roadmap expansion checks"
CheckText "README.md" "## v014-p1-s5 Current State"
CheckText "README.md" "Current slice: v014-p1-s9"
CheckText "full-roadmap.md" "## v014-p1-s5 - Add roadmap expansion checks"
CheckText "full-roadmap.md" "Current slice: v014-p1-s9"
CheckJsonText "full-roadmap.json" '"current_linear_development_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"current_status": "v014-p1-s9 ready for Thor review"'
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"roadmap_name": "Market Manager Platform \u2014 Master System Full Roadmap"'
CheckJsonText "full-roadmap.json" '"status": "active_owner_gated"'
CheckJsonText "full-roadmap.json" '"Master System is platform-level, not Roadside-only"'
CheckJsonText "full-roadmap.json" '"Master System is Thor''s private owner/developer-only command system for the Market Manager Platform"'
CheckJsonText "full-roadmap.json" '"approved_in": "v012-p1-s4"'
CheckJsonText "full-roadmap.json" '"Original roadmap = strategic order. Expanded phases and slices = tactical build depth."'
CheckJsonText "full-roadmap.json" '"localhost_route_built": false'
CheckJsonText "full-roadmap.json" '"runtime_server_built": false'
CheckJsonText "full-roadmap.json" '"api_listener_built": false'
CheckJsonText "full-roadmap.json" '"api_route_added": false'
CheckJsonText "full-roadmap.json" '"api_write_added": false'
CheckJsonText "full-roadmap.json" '"command_runner_added": false'
CheckJsonText "full-roadmap.json" '"live_data_connected": false'
CheckJsonText "full-roadmap.json" '"automation_enabled": false'
CheckJsonText "full-roadmap.json" '"release_published": false'
CheckJsonText "full-roadmap.json" '"github_push_performed": false'
CheckJsonText "full-roadmap.json" '"deployment_performed": false'
CheckJsonText "full-roadmap.json" '"version_id": "v014"'
CheckJsonText "full-roadmap.json" '"title": "Smoke check and acceptance evidence polish"'
CheckJsonText "full-roadmap.json" '"expansion_focus": "finish static foundation, evidence, smoke checks, rollback notes, and v0.1 lock"'
CheckJsonText "full-roadmap.json" '"Owner approval required before advancing."'
CheckJsonText "full-roadmap.json" '"Passing checks alone does not approve work."'
CheckJsonText "full-roadmap.json" '"id": "v014-p0"'
CheckJsonText "full-roadmap.json" '"id": "v014-p1"'
CheckJsonText "full-roadmap.json" '"id": "v014-p2"'
CheckJsonText "full-roadmap.json" '"id": "v014-p3"'
CheckJsonText "full-roadmap.json" '"id": "v014-p0-s1"'
CheckJsonText "full-roadmap.json" '"id": "v014-p0-s7"'
CheckJsonText "full-roadmap.json" '"id": "v014-p1-s5"'
CheckJsonText "full-roadmap.json" '"title": "Add roadmap expansion checks"'
CheckJsonText "full-roadmap.json" '"total_phases": 4'
CheckJsonText "full-roadmap.json" '"total_slices": 30'
CheckJsonText "full-roadmap.json" '"v014_p1_s4_owner_approved": true'
CheckJsonText "full-roadmap.json" '"roadmap_expansion_checks_implemented_v014_p1_s5": true'
CheckJsonText "full-roadmap.json" '"roadmap_expansion_check_target_count_v014_p1_s5": 20'
CheckJsonText "full-roadmap.json" '"v014_p1_s5_manifest": "Manifest json/v014-p1-s5-manifest.json"'
CheckJsonText "Manifest json\v014-p1-s5-manifest.json" '"roadmap_expansion_checks_implemented": true'
CheckJsonText "Manifest json\v014-p1-s5-manifest.json" '"roadmap_expansion_target_count": 20'
CheckJsonText "Manifest json\v014-p1-s5-manifest.json" '"roadmap_parser_built": false'
CheckText "docs\patches\v014-p1-s5-patch-readme.md" "No live checker runner, UI-triggered checker, roadmap parser"

Write-Host "v014-p1-s6 implemented placeholder tracker checks"
CheckPath "docs\ui\v014-p1-s6-master-home-placeholder-tracker-checks-implementation.md"
CheckPath "docs\evidence\v014-p1-s6-placeholder-tracker-checks-implementation-ledger.md"
CheckPath "docs\reviews\v014-p1-s6-placeholder-tracker-checks-implementation.md"
CheckPath "docs\smoke\v014-p1-s6-placeholder-tracker-checks-implementation-check.md"
CheckPath "docs\progress\v014-p1-s6-evidence.md"
CheckPath "docs\acceptance-tests\v014-p1-s6.md"
CheckPath "docs\dev-prompts\v014-p1-s6.md"
CheckPath "docs\patches\v014-p1-s6-patch-readme.md"
CheckPath "docs\ui\v014-p1-s6-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json\v014-p1-s6-manifest.json"
CheckPath "scripts\master_system_v014_p1_s6_check.cmd"
CheckPath "scripts\master_system_v014_p1_s6_check.ps1"
CheckNotPath "v014-p1-s6-manifest.json"
CheckJsonValid "Manifest json\v014-p1-s6-manifest.json"
CheckJsonValid "CLEANUP\changed-files-v014-p1-s6.json"
CheckText "apps\master-system\web\routes\master\index.html" "v014-p1-s6 implements placeholder tracker checks for owner review."
CheckText "docs\ui\v014-p1-s6-master-home-placeholder-tracker-checks-implementation.md" "This slice continues v014 Phase 1 smoke-check updates."
CheckText "docs\ui\v014-p1-s6-master-home-placeholder-tracker-checks-implementation.md" "Placeholder tracker check target count: 24."
CheckText "docs\evidence\v014-p1-s6-placeholder-tracker-checks-implementation-ledger.md" "Placeholder tracker checks implemented: true."
CheckText "docs\evidence\v014-p1-s6-placeholder-tracker-checks-implementation-ledger.md" "Placeholder tracker target count: 24."
CheckText "docs\reviews\v014-p1-s6-placeholder-tracker-checks-implementation.md" "v014-p1-s5 is recorded as owner-approved."
CheckText "docs\smoke\v014-p1-s6-placeholder-tracker-checks-implementation-check.md" "Run .\scripts\master_system_v014_p1_s6_check.cmd and expect RESULT: PASS."
CheckText "docs\progress\v014-p1-s6-evidence.md" "Current checker command: .\scripts\master_system_v014_p1_s6_check.cmd"
CheckText "docs\acceptance-tests\v014-p1-s6.md" "Slice: v014-p1-s6 - Add placeholder tracker checks"
CheckText "docs\dev-prompts\v014-p1-s6.md" "Add placeholder tracker checks after v014-p1-s5 owner approval."
CheckText "docs\releases\v0.1.0-notes.md" "## v014-p1-s6 - Add placeholder tracker checks"
CheckText "README.md" "## v014-p1-s6 Current State"
CheckText "README.md" "Current slice: v014-p1-s9"
CheckText "full-roadmap.md" "## v014-p1-s6 - Add placeholder tracker checks"
CheckText "full-roadmap.md" "Current slice: v014-p1-s9"
CheckPath "docs\planning\deferred-tracker.md"
CheckText "docs\planning\deferred-tracker.md" "Deferred work must not be silently built early."
CheckPath "docs\tracking\missing-deferred-tracker.md"
CheckText "docs\tracking\missing-deferred-tracker.md" "A listed item is not permission to build it."
CheckPath "docs\placeholder-pages\v012-p0-s1-placeholder-pages-review.md"
CheckText "docs\placeholder-pages\v012-p0-s1-placeholder-pages-review.md" "A placeholder page review is not permission to build the page."
CheckPath "docs\placeholder-pages\v012-p0-s2-placeholder-page-gaps-record.md"
CheckText "docs\placeholder-pages\v012-p0-s2-placeholder-page-gaps-record.md" "A placeholder gap record is not permission to build."
CheckPath "docs\reviews\v012-p0-s1-placeholder-pages-review-summary.md"
CheckText "docs\reviews\v012-p0-s1-placeholder-pages-review-summary.md" "Placeholder page review boundary recorded."
CheckPath "docs\reviews\v012-p0-s2-placeholder-page-gaps-review.md"
CheckText "docs\reviews\v012-p0-s2-placeholder-page-gaps-review.md" "Placeholder page gaps record created."
CheckPath "docs\smoke\v012-p0-s1-placeholder-pages-review-check.md"
CheckText "docs\smoke\v012-p0-s1-placeholder-pages-review-check.md" "This check confirms that placeholder page review was recorded without page implementation, runtime work, or release work."
CheckPath "docs\smoke\v012-p0-s2-placeholder-page-gaps-check.md"
CheckText "docs\smoke\v012-p0-s2-placeholder-page-gaps-check.md" "This check confirms that placeholder page gaps were recorded without implementation."
CheckPath "docs\architecture\api-placeholder-layer.md"
CheckText "docs\architecture\api-placeholder-layer.md" "These are static API placeholder contracts only."
CheckPath "docs\architecture\master-ai-placeholder-routes.md"
CheckText "docs\architecture\master-ai-placeholder-routes.md" "These routes create private owner/developer Master AI placeholder shells for future AI boundary work."
CheckPath "docs\architecture\lab-ai-placeholder-routes.md"
CheckText "docs\architecture\lab-ai-placeholder-routes.md" "These routes create private owner/developer Lab AI placeholder shells for future AI testing and proof-boundary work."
CheckPath "docs\architecture\local-model-boundary-placeholder.md"
CheckText "docs\architecture\local-model-boundary-placeholder.md" "This route creates a private owner/developer local model boundary placeholder shell for future local model handoff and update-boundary work."
CheckPath "docs\architecture\ai-approval-gate-placeholder.md"
CheckText "docs\architecture\ai-approval-gate-placeholder.md" "This route creates a private owner/developer AI approval gate placeholder shell for future approval review work."
CheckPath "docs\architecture\ai-review-queue-placeholder.md"
CheckText "docs\architecture\ai-review-queue-placeholder.md" "This route creates a private owner/developer AI review queue placeholder shell for future review-only AI work."
CheckPath "docs\api\health-placeholder.md"
CheckText "docs\api\health-placeholder.md" "It is a static API placeholder contract only."
CheckPath "docs\api\master-status-placeholder.md"
CheckText "docs\api\master-status-placeholder.md" "It is a static API placeholder contract only."
CheckPath "docs\api\master-console-placeholder-routes.md"
CheckText "docs\api\master-console-placeholder-routes.md" "They are static API placeholder contracts only."
CheckPath "docs\api\dev-console-placeholder-routes.md"
CheckText "docs\api\dev-console-placeholder-routes.md" "They are static API placeholder contracts only."
CheckPath "docs\api\ai-lab-edge-placeholder-routes.md"
CheckText "docs\api\ai-lab-edge-placeholder-routes.md" "They are static API placeholder contracts only."
CheckPath "docs\architecture\dev-route-shell.md"
CheckText "docs\architecture\dev-route-shell.md" "- Deferred tracker placeholder"
CheckPath "docs\architecture\environment-boundaries.md"
CheckText "docs\architecture\environment-boundaries.md" "Development may contain shells, placeholders, test fixtures, documentation, acceptance checks, and unfinished future planning."
CheckPath "docs\tracking\missing-deferred-tracker.md"
CheckText "docs\tracking\missing-deferred-tracker.md" "No missing or deferred item is being built in this slice."
CheckPath "docs\placeholder-pages\v012-p0-s2-placeholder-page-gaps-record.md"
CheckText "docs\placeholder-pages\v012-p0-s2-placeholder-page-gaps-record.md" "Placeholder pages exist as review candidates."
CheckJsonValid "full-roadmap.json"
CheckJsonText "full-roadmap.json" '"placeholder_tracker_checks_implemented_v014_p0_s5": false'
CheckJsonText "full-roadmap.json" '"current_linear_development_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"current_status": "v014-p1-s9 ready for Thor review"'
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v014_p1_s5_owner_approved": true'
CheckJsonText "full-roadmap.json" '"placeholder_tracker_checks_implemented_v014_p1_s6": true'
CheckJsonText "full-roadmap.json" '"placeholder_tracker_check_target_count_v014_p1_s6": 24'
CheckJsonText "full-roadmap.json" '"v014_p1_s6_manifest": "Manifest json/v014-p1-s6-manifest.json"'
CheckJsonText "full-roadmap.json" '"placeholder_tracker_parser_built_v014_p1_s6": false'
CheckJsonText "full-roadmap.json" '"deferred_tracker_parser_built_v014_p1_s6": false'
CheckJsonText "full-roadmap.json" '"runtime_route_server_api_built_v014_p1_s6": false'
CheckJsonText "full-roadmap.json" '"api_route_added_v014_p1_s6": false'
CheckJsonText "full-roadmap.json" '"command_runner_added_v014_p1_s6": false'
CheckJsonText "full-roadmap.json" '"automation_enabled_v014_p1_s6": false'
CheckJsonText "full-roadmap.json" '"release_published_v014_p1_s6": false'
CheckJsonText "full-roadmap.json" '"github_push_performed_v014_p1_s6": false'
CheckJsonText "full-roadmap.json" '"deployment_performed_v014_p1_s6": false'
CheckJsonText "Manifest json\v014-p1-s6-manifest.json" '"placeholder_tracker_checks_implemented": true'
CheckJsonText "Manifest json\v014-p1-s6-manifest.json" '"placeholder_tracker_target_count": 24'
CheckJsonText "Manifest json\v014-p1-s6-manifest.json" '"placeholder_tracker_parser_built": false'
CheckJsonText "Manifest json\v014-p1-s6-manifest.json" '"deferred_tracker_parser_built": false'
CheckText "docs\patches\v014-p1-s6-patch-readme.md" "No live checker runner, UI-triggered checker, placeholder tracker parser"


Write-Host "v014-p1-s7 implemented PASS/FAIL output cleanup"
CheckPath "docs\ui\v014-p1-s7-master-home-pass-fail-output-cleanup-implementation.md"
CheckPath "docs\evidence\v014-p1-s7-pass-fail-output-cleanup-implementation-ledger.md"
CheckPath "docs\reviews\v014-p1-s7-pass-fail-output-cleanup-implementation.md"
CheckPath "docs\smoke\v014-p1-s7-pass-fail-output-cleanup-implementation-check.md"
CheckPath "docs\progress\v014-p1-s7-evidence.md"
CheckPath "docs\acceptance-tests\v014-p1-s7.md"
CheckPath "docs\dev-prompts\v014-p1-s7.md"
CheckPath "docs\patches\v014-p1-s7-patch-readme.md"
CheckPath "docs\ui\v014-p1-s7-master-home-previous-index-snapshot.html.txt"
CheckPath "Manifest json\v014-p1-s7-manifest.json"
CheckPath "scripts\master_system_v014_p1_s7_check.cmd"
CheckPath "scripts\master_system_v014_p1_s7_check.ps1"
CheckNotPath "v014-p1-s7-manifest.json"
CheckJsonValid "Manifest json\v014-p1-s7-manifest.json"
CheckJsonValid "CLEANUP\changed-files-v014-p1-s7.json"
CheckText "apps\master-system\web\routes\master\index.html" "v014-p1-s7 implements PASS/FAIL output cleanup for owner review."
CheckText "docs\ui\v014-p1-s7-master-home-pass-fail-output-cleanup-implementation.md" "This slice continues v014 Phase 1 smoke-check updates."
CheckText "docs\ui\v014-p1-s7-master-home-pass-fail-output-cleanup-implementation.md" "Output cleanup rule count carried forward from v014-p0-s6: 18."
CheckText "docs\evidence\v014-p1-s7-pass-fail-output-cleanup-implementation-ledger.md" "PASS/FAIL output cleanup implemented: true."
CheckText "docs\evidence\v014-p1-s7-pass-fail-output-cleanup-implementation-ledger.md" "Final RESULT line preserved: true."
CheckText "docs\reviews\v014-p1-s7-pass-fail-output-cleanup-implementation.md" "v014-p1-s6 is recorded as owner-approved."
CheckText "docs\smoke\v014-p1-s7-pass-fail-output-cleanup-implementation-check.md" "Run .\scripts\master_system_v014_p1_s7_check.cmd and expect RESULT: PASS."
CheckText "docs\progress\v014-p1-s7-evidence.md" "Current checker command: .\scripts\master_system_v014_p1_s7_check.cmd"
CheckText "docs\acceptance-tests\v014-p1-s7.md" "Slice: v014-p1-s7 - Add PASS/FAIL output cleanup"
CheckText "docs\dev-prompts\v014-p1-s7.md" "Add PASS/FAIL output cleanup after v014-p1-s6 owner approval."
CheckText "docs\releases\v0.1.0-notes.md" "## v014-p1-s7 - Add PASS/FAIL output cleanup"
CheckText "README.md" "## v014-p1-s7 Current State"
CheckText "README.md" "Current slice: v014-p1-s9"
CheckText "full-roadmap.md" "## v014-p1-s7 - Add PASS/FAIL output cleanup"
CheckText "full-roadmap.md" "Current slice: v014-p1-s9"
CheckText "scripts\master_system_smoke_check.ps1" 'Write-Host "Active slice: v014-p1-s9"'
CheckText "scripts\master_system_smoke_check.ps1" 'Write-Host "Last approved slice: v014-p1-s8"'
CheckText "scripts\master_system_smoke_check.ps1" 'Write-Host "Next owner-gated slice: v014-p2-s1 - Run smoke check"'
CheckText "scripts\master_system_smoke_check.ps1" 'Write-Host "PASS: $msg"'
CheckText "scripts\master_system_smoke_check.ps1" 'Write-Host "FAIL: $msg"'
CheckText "scripts\master_system_smoke_check.ps1" "RESULT: PASS"
CheckText "scripts\master_system_smoke_check.ps1" "RESULT: FAIL ("
CheckText "scripts\master_system_smoke_check.ps1" "Repo root: repository root resolved from scripts directory"
CheckText "scripts\master_system_v01_check.ps1" 'Write-Host "Active slice: v014-p1-s9"'
CheckText "scripts\master_system_v01_check.ps1" 'Write-Host "PASS: $msg"'
CheckText "scripts\master_system_v01_check.ps1" 'Write-Host "FAIL: $msg"'
CheckJsonValid "full-roadmap.json"
CheckJsonText "full-roadmap.json" '"current_linear_development_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"current_status": "v014-p1-s9 ready for Thor review"'
CheckJsonText "full-roadmap.json" '"current_phase": "v014-p1"'
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v014_p1_s6_owner_approved": true'
CheckJsonText "full-roadmap.json" '"pass_fail_output_cleanup_implemented_v014_p1_s7": true'
CheckJsonText "full-roadmap.json" '"pass_fail_output_cleanup_rule_count_v014_p1_s7": 18'
CheckJsonText "full-roadmap.json" '"v014_p1_s7_manifest": "Manifest json/v014-p1-s7-manifest.json"'
CheckJsonText "full-roadmap.json" '"live_checker_runner_built_v014_p1_s7": false'
CheckJsonText "full-roadmap.json" '"ui_triggered_checker_built_v014_p1_s7": false'
CheckJsonText "full-roadmap.json" '"checker_log_parser_built_v014_p1_s7": false'
CheckJsonText "full-roadmap.json" '"runtime_route_server_api_built_v014_p1_s7": false'
CheckJsonText "full-roadmap.json" '"api_route_added_v014_p1_s7": false'
CheckJsonText "full-roadmap.json" '"command_runner_added_v014_p1_s7": false'
CheckJsonText "full-roadmap.json" '"automation_enabled_v014_p1_s7": false'
CheckJsonText "full-roadmap.json" '"release_published_v014_p1_s7": false'
CheckJsonText "full-roadmap.json" '"github_push_performed_v014_p1_s7": false'
CheckJsonText "full-roadmap.json" '"deployment_performed_v014_p1_s7": false'
CheckJsonText "Manifest json\v014-p1-s7-manifest.json" '"pass_fail_output_cleanup_implemented": true'
CheckJsonText "Manifest json\v014-p1-s7-manifest.json" '"pass_fail_output_cleanup_rule_count": 18'
CheckJsonText "Manifest json\v014-p1-s7-manifest.json" '"live_checker_runner_built": false'
CheckJsonText "Manifest json\v014-p1-s7-manifest.json" '"ui_triggered_checker_built": false'
CheckText "docs\patches\v014-p1-s7-patch-readme.md" "No live checker runner, UI-triggered checker, checker log parser"


Write-Host "v014-p1-s8 stale checker expectations verified"
CheckPath "scripts\master_system_active_slice_check.ps1"
CheckPath "scripts\master_system_quick_check.cmd"
CheckPath "scripts\master_system_v014_p1_s8_check.cmd"
CheckPath "scripts\master_system_v014_p1_s8_check.ps1"
CheckPath "docs\ui\v014-p1-s8-master-home-stale-checker-expectations-verification.md"
CheckPath "docs\evidence\v014-p1-s8-stale-checker-expectations-verification-ledger.md"
CheckPath "docs\smoke\v014-p1-s8-stale-checker-expectations-verification-check.md"
CheckPath "Manifest json\v014-p1-s8-manifest.json"
CheckText "scripts\master_system_v014_p1_s8_check.ps1" "active-slice validation"
CheckText "docs\patches\v014-p1-s8-patch-readme.md" "The normal slice command is intentionally short."
CheckText "README.md" "Current slice: v014-p1-s9"
CheckText "full-roadmap.md" "Current slice: v014-p1-s9"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"normal_slice_check_shortened_v014_p1_s8": true'


Write-Host ""
Write-Host "v014-p1-s9 owner checker review gate"
CheckPath "scripts\master_system_active_slice_check.ps1"
CheckPath "scripts\master_system_quick_check.cmd"
CheckPath "scripts\master_system_v014_p1_s9_check.cmd"
CheckPath "scripts\master_system_v014_p1_s9_check.ps1"
CheckPath "docs\ui\v014-p1-s9-master-home-owner-checker-review-gate.md"
CheckPath "docs\evidence\v014-p1-s9-owner-checker-review-gate-ledger.md"
CheckPath "docs\smoke\v014-p1-s9-owner-checker-review-gate-check.md"
CheckPath "Manifest json\v014-p1-s9-manifest.json"
CheckText "scripts\master_system_v014_p1_s9_check.ps1" "active-slice validation"
CheckText "docs\patches\v014-p1-s9-patch-readme.md" "The normal slice command is intentionally short."
CheckText "README.md" "Current slice: v014-p1-s9"
CheckText "full-roadmap.md" "Current slice: v014-p1-s9"
CheckJsonText "full-roadmap.json" '"current_slice": "v014-p1-s9"'
CheckJsonText "full-roadmap.json" '"last_approved_slice": "v014-p1-s8"'
CheckJsonText "full-roadmap.json" '"next_slice": "v014-p2-s1 - Run smoke check"'
CheckJsonText "full-roadmap.json" '"v014_p1_s8_owner_approved": true'
CheckJsonText "full-roadmap.json" '"v014_p1_s9_owner_checker_review_gate_added": true'
CheckJsonText "full-roadmap.json" '"normal_slice_check_remains_short_v014_p1_s9": true'
CheckJsonText "full-roadmap.json" '"phase2_started_automatically_v014_p1_s9": false'

if ($issues -eq 0) {
  Write-Host ""
  Write-Host "RESULT: PASS"
  exit 0
} else {
  Write-Host ""
  Write-Host ("RESULT: FAIL (" + $issues + " issue(s))")
  exit 1
}

# v015-p1-s1 note: normal slice checks use master_system_active_slice_check.ps1; this file remains optional deep audit evidence.

# v015-p1-s2 note: normal slice checks use master_system_active_slice_check.ps1; this file remains optional deep audit evidence.

# v015-p1-s3 note: normal slice checks use master_system_active_slice_check.ps1; this file remains optional deep audit evidence.

# v015-p1-s4 note: normal slice checks use master_system_active_slice_check.ps1; this file remains optional deep audit evidence.

# v015-p1-s5 note: normal slice checks use master_system_active_slice_check.ps1; this file remains optional deep audit evidence.

# v015-p1-s6 note: normal slice checks use master_system_active_slice_check.ps1; this file remains optional deep audit evidence.

# v015-p1-s7 note: normal slice checks use master_system_active_slice_check.ps1; this file remains optional deep audit evidence.

# v015-p1-s8 note: normal slice checks use master_system_active_slice_check.ps1; this file remains optional deep audit evidence.


# v015-p1-s9 optional audit note
# Normal per-slice validation for v015-p1-s9 uses scripts/master_system_active_slice_check.ps1.
# Full cumulative audit remains optional deep review only.


# v015-p1-s10 optional audit note
# Normal per-slice validation for v015-p1-s10 uses scripts/master_system_active_slice_check.ps1.
# Full cumulative audit remains optional deep review only.


# v015-p1-s11 optional audit note
# Normal per-slice validation for v015-p1-s11 uses scripts/master_system_active_slice_check.ps1.
# Full cumulative audit remains optional deep review only.


# v015-p1-s12 optional audit note
# Normal per-slice validation for v015-p1-s12 uses scripts/master_system_active_slice_check.ps1.
# Full cumulative audit remains optional deep review only.


# v015-p2-s1 optional audit note
# Normal per-slice validation for v015-p2-s1 uses scripts/master_system_active_slice_check.ps1.
# Full cumulative audit remains optional deep review only.


# v015-p2-s2 optional audit note
# Normal per-slice validation for v015-p2-s2 uses scripts/master_system_active_slice_check.ps1.
# Full cumulative audit remains optional deep review only.


# v015-p2-s3 optional audit note
# Normal per-slice validation for v015-p2-s3 uses scripts/master_system_active_slice_check.ps1.
# Full cumulative audit remains optional deep review only.


# v015-p2-s4 optional audit note
# Normal per-slice validation for v015-p2-s4 uses scripts/master_system_active_slice_check.ps1.
# Full cumulative audit remains optional deep review only.


# v015-p2-s5 optional audit note
# Normal per-slice validation for v015-p2-s5 uses scripts/master_system_active_slice_check.ps1.
# Full cumulative audit remains optional deep review only.


# v015-p2-s6 optional audit note
# Normal per-slice validation for v015-p2-s6 uses scripts/master_system_active_slice_check.ps1.
# Full cumulative audit remains optional deep review only.


# v015-p2-s7 optional audit note
# Normal per-slice validation for v015-p2-s7 uses scripts/master_system_active_slice_check.ps1.
# Full cumulative audit remains optional deep review only.


# v015-p2-s8 optional audit note
# Normal per-slice validation for v015-p2-s8 uses scripts/master_system_active_slice_check.ps1.
# Full cumulative audit remains optional deep review only.


# v015-p2-s9 optional audit note
# Normal per-slice validation uses scripts/master_system_active_slice_check.ps1.
# Full cumulative smoke audit remains optional deep-review only.


# v015-p3-s3 optional audit note
# Normal per-slice validation uses scripts/master_system_active_slice_check.ps1.
# Full cumulative smoke audit remains optional deep-review only.


# v015-p3-s4 optional audit note
# Normal per-slice validation uses scripts/master_system_active_slice_check.ps1.
# Full cumulative smoke audit remains optional deep-review only.


# v015-p3-s5 optional audit note
# Normal per-slice validation uses scripts/master_system_active_slice_check.ps1.
# Full cumulative smoke audit remains optional deep-review only.


# v015-p3-s6 optional audit note
# Normal per-slice validation uses scripts/master_system_active_slice_check.ps1.
# Full cumulative smoke audit remains optional deep-review only.
