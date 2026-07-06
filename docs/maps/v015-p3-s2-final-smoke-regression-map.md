# v015-p3-s2 — Final Smoke/Regression Map

This map records where the v015 Phase 3 final smoke/regression check evidence is visible and documented.

## Evidence Targets

- `full-roadmap.json`
- `README.md`
- `full-roadmap.md`
- `apps/master-system/web/routes/master/index.html`
- `docs/checks/v015-p3-s2-final-smoke-regression-checks.md`
- `docs/evidence/v015-p3-s2-final-smoke-regression-ledger.md`
- `docs/evidence/v015-p3-s2-final-smoke-regression.json`
- `docs/maps/v015-p3-s2-final-smoke-regression-map.md`
- `docs/ui/v015-p3-s2-master-home-final-smoke-regression.md`
- `docs/reviews/v015-p3-s2-final-smoke-regression-review.md`
- `docs/smoke/v015-p3-s2-final-smoke-regression-smoke.md`
- `docs/progress/v015-p3-s2-evidence.md`
- `docs/acceptance-tests/v015-p3-s2.md`
- `docs/dev-prompts/v015-p3-s2.md`
- `docs/patches/v015-p3-s2-patch-readme.md`
- `docs/releases/v015-p3-s2-final-smoke-regression-note.md`
- `Manifest json/v015-p3-s2-manifest.json`
- `CLEANUP/changed-files-v015-p3-s2.json`
- `CLEANUP/PATCH-INSTRUCTIONS-v015-p3-s2.md`
- `CLEANUP/PATCH-README-v015-p3-s2.md`
- `scripts/master_system_active_slice_check.ps1`
- `scripts/master_system_v015_p3_s2_check.ps1`
- `scripts/master_system_v015_p3_s2_check.cmd`

## Optional Deep Audit Targets

- `scripts/master_system_smoke_check.cmd`
- `scripts/master_system_v01_check.cmd`

## Gate Boundary

The `/master` static page receives a readable final smoke/regression panel only. No runtime checker runner, UI-triggered checker, browser automation, route/API/server, command runner, automation, release, deploy, push, tag, rollback execution, rescue execution, or owner-gate bypass is added.
