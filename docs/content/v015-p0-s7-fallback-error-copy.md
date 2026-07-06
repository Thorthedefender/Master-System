# v015-p0-s7 Fallback/Error Copy

Status: ready for Thor review

Owner approval recorded: APPROVED: v015-p0-s6

Current slice: v015-p0-s7

Next owner-gated slice: v015-p0-s8 - Add smoke/acceptance checks

## Purpose

This slice adds static fallback/error copy for v015 planned or not-built surfaces.

The copy is owner-facing explanatory text only. It does not add runtime error handling, a fallback handler, a server route, an API route, a command runner, automation, live data, database access, network integration, credential handling, release, deploy, push, tag, live checker execution, rollback runner, rescue runner, or automatic fix runner.

## Fallback Copy Items

- Show a friendly static message when a planned v015 surface is not built yet.
- Tell the owner the current slice is read-only and owner-gated.
- Tell the owner the normal check is the short active-slice check.
- Tell the owner the full cumulative audit is optional deep review only.
- Tell the owner no runtime server or API is required for this static preview.
- Tell the owner no live data, database, network, or credential connection exists.
- Tell the owner the next slice remains locked until explicit approval.
- Tell the owner fallback copy is explanatory text, not error-handling code.
- Tell the owner any future real error handling must be separately approved.
- Tell the owner passing checks alone does not approve the next slice.
- Tell the owner release, deploy, push, and tag actions are not part of this slice.
- Tell the owner rollback/rescue/fix runners are not activated by fallback copy.

## Error Copy Rules

- Use plain English before internal labels.
- Make owner action clear: inspect, run short check, approve explicitly.
- Avoid wording that implies live monitoring, live recovery, or automatic repair.
- Avoid wording that implies a backend, API, database, or network dependency exists.
- Do not call a planned placeholder a finished feature.
- Keep optional deep-audit language separate from the normal check command.
- Use locked-next-slice wording anywhere future work is mentioned.

## Copy Targets

- apps/master-system/web/routes/master/index.html
- docs/content/v015-p0-s7-fallback-error-copy.md
- docs/evidence/v015-p0-s7-fallback-error-copy-ledger.md
- docs/planning/v015-p0-s7-fallback-error-copy-map.md
- docs/planning/v015-p0-s7-fallback-error-copy.json
- docs/ui/v015-p0-s7-master-home-fallback-error-copy.md
- docs/reviews/v015-p0-s7-fallback-error-copy-review.md
- docs/smoke/v015-p0-s7-fallback-error-copy-smoke.md
- docs/progress/v015-p0-s7-evidence.md
- docs/acceptance-tests/v015-p0-s7.md
- docs/dev-prompts/v015-p0-s7.md
- docs/patches/v015-p0-s7-patch-readme.md
- docs/releases/v015-p0-s7-fallback-error-copy-note.md
- Manifest json/v015-p0-s7-manifest.json
- CLEANUP/changed-files-v015-p0-s7.json

## Explicitly Not Started

- runtime route/server/API
- command runner or shell runner
- automation, scheduler, worker, or queue
- database, migration, schema write, seed write, or cache write
- network integration or external service dependency
- credential or secret handling
- release publish, deploy, push, or tag
- live checker runner or UI-triggered checker
- rollback/rescue/fix runner
- live data or operational control
- actual runtime fallback handler
- automatic error handling behavior

## Checker Decision

Normal v015-p0-s7 check uses the fast active-slice checker.

Full cumulative audit is retained for intentional deep review only.

Passing checks alone does not approve v015-p0-s7.

Thor must approve with: APPROVED: v015-p0-s7.

## Next Locked Candidate

v015-p0-s8 - Add smoke/acceptance checks

v015-p0-s8 does not begin automatically.
