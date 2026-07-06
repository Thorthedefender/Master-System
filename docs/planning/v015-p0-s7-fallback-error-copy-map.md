# v015-p0-s7 Fallback/Error Copy Map

Status: ready for Thor review

This map identifies where static fallback/error copy appears and where it remains documentation-only.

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

## Error Copy Rules

- Use plain English before internal labels.
- Make owner action clear: inspect, run short check, approve explicitly.
- Avoid wording that implies live monitoring, live recovery, or automatic repair.
- Avoid wording that implies a backend, API, database, or network dependency exists.
- Do not call a planned placeholder a finished feature.
- Keep optional deep-audit language separate from the normal check command.
- Use locked-next-slice wording anywhere future work is mentioned.

## Handoff

v015-p0-s8 - Add smoke/acceptance checks is reserved for smoke/acceptance checks and remains locked until owner approval.
