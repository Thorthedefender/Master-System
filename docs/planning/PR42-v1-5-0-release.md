# PR #42 — Update clients and server to v1.5.0

Status: **Expanded objectives and staged planning (2026-12-25); runtime implementation and acceptance not yet established.**

## Original approved scope

- Update MSC clients to v1.5.0
- Update MSC server to v1.5.0
- Synchronize versioning across deliverables
- Run migration and compatibility checks
- Perform release validation and deployment verification

## Dependency and baseline gate

PR42 prepares the v1.5.0 coordinated release only after accepted PR37–41 source and audit. It is currently a reserved pre-PR36 branch at `1d5db6a`. This objective plan does not authorize version bumps on live systems, official signing, public release, CI or deployment. Keep all work in this existing PR branch. No new PRs, no advancing `main`, no merge/release/deployment authorization, no intentional GitHub Actions trigger or dispatch. Preserve prior source and state. No force-push. All tests must use synthetic/disposable data and isolate external effects.

## Observed source inventory

- Observed v1.4.1 version points: `android/app/build.gradle`, `desktop/msc_control_center.py`, `config/msc-update-manifest.json`; checked-in workflow titles/artifact names also reference v1.4.1. Do not edit workflow files or run Actions without a separately approved exact plan.
- `deploy/unraid/compose.yml`, `bootstrap.sh`, `backup.sh`, `readiness.sh`, `update-check.sh`, `ops/auto-update/*` define release/update workflows. `msc-main-auto-update.yml` can advance deployment references after tested main, so main is strictly out of scope.

## Executable objectives

| ID | Objective | Engineering deliverable | Minimum acceptance and failure proof | Status |
|---|---|---|---|---|
| PR42-01 | Release input freeze | Pin accepted PR41 audited tree, all client/service compatibility and unresolved blockers; trace required versions and artifacts. | All required dependencies match; wrong pin, dirty source or unaccepted critical blocker fails the preflight. | OPEN |
| PR42-02 | Version source inventory | Enumerate mutable version metadata, client display, build, manifest, server compatibility and generated artifact naming. | Deterministic inventory before changing any value; preserve intentional historical references and old upgrade compatibility. | OPEN |
| PR42-03 | Coordinated version contract | Define v1.5.0 server and client versions, update schema/range, update-manifest consistency and legacy v1.4.1 behavior. | Independent contract test rejects stale/mixed manifest, wrong artifact and downgrade; no publication. | OPEN |
| PR42-04 | Server package preparation | Produce isolated reproducible server build/package with exact tree, dependency inventory and SHA-256. | Two clean builds byte match where feasible; machine/platform limitations recorded, no credentials or live state bundled. | OPEN |
| PR42-05 | Windows native packaging | Build portable self-test and final x64 EXE only on authorized matching toolchain; preserve device identity and update behavior. | Version and checksum match manifest; portable tests separate from actual Windows/Authenticode acceptance. | OPEN |
| PR42-06 | Android native packaging | Build the reviewed MSC Android client using the approved toolchain; preserve stable approved signing continuity and data update eligibility. | SDK checks include same signer, upgrade code and wrong signer rejection; actual no-uninstall device test separate. | OPEN |
| PR42-07 | Release trust and signature workflow | Define official release signing identity/custody and verification paths distinct from TEST; keep keys owner-controlled. | Only synthetic signer rehearsed without approval; altered/wrong signer, stale signature and exact artifact mismatch deny; no key material shared. | OPEN |
| PR42-08 | Migration and backward compatibility | Test exact old accepted snapshot → v1.5.0 on disposable stores, DB integrity, isolated rollback/restart, certificate and protocol negotiation. | Prior state preserved on failure; no destructive data migrations or production network changes without separate approval. | OPEN |
| PR42-09 | Update continuity and rollback | Rehearse staged signed update, failed health, replay protection and recovery with verified prior known-good generation. | Independent status and health evidence; no manual force or insecure fallback; device update acceptance separate. | OPEN |
| PR42-10 | Release evidence and CI gate | Prepare exact source, artifact manifest, test inventory and owner review. If actual hosted CI needed, obtain one explicit authorization per workflow/run. | Read actual selected job/digest, distinguish synthetic/local/CI/physical, deny missing or wrong evidence; no Actions dispatch by default. | OPEN |
| PR42-11 | Operational deployment rehearsal | Validate release readiness/backup, target configuration, rollback scripts and system health on disposable test targets. | No real host settings, deployment ref, DNS, release publication or main update; explicit unknowns for real Unraid readiness. | OPEN |
| PR42-12 | Release acceptance and promotion proposal | Produce owner-readable release notes, exact artifacts, reviewed risks, physical evidence, approval and rollback checklist. | Only Thor can authorize official promotion/deployment; prior release preserved; no automatic release acceptance from local tests. | OPEN |

## Execution and evidence rules

- Start with a verified accepted upstream baseline and source inventory. Retain exact branch/commit/tree and each declared test entrypoint; identify any mismatch as a blocker rather than overwriting branch history.
- Work in small cohesive implementation commits in this existing PR. Use local unit, integration and fault tests first; include positive, denial, interrupted/retry and recovery cases. All planned items are OPEN; an implementation submission is not formal product or host acceptance.
- For each item record source/receipt pins, changed paths, actual local command and result, unresolved scope, impact, rollback and owner decision required if any. No placeholders marked complete. Update the existing status table only with evidence.
- Separate actual physical/live-system acceptance and deployment. Never dispatch or knowingly trigger GitHub Actions absent separate approval; do not change workflow triggers as a workaround. Any destructive, real-data, external communication, financial, production, or release-affecting action needs independent explicit authorization.
