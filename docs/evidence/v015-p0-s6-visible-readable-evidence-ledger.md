# v015-p0-s6 Visible/Readable Evidence Ledger

Status: ready for Thor review

Owner approval recorded: APPROVED: v015-p0-s5

Visible item count: 10

Readability rule count: 6

Evidence target count: 15

Not-started item count: 10

Expected normal result: RESULT: PASS

Active-slice issue count: 0

Next locked candidate: v015-p0-s7 - Add fallback/error copy

v015-p0-s7 started automatically: false

Passing checks approve next slice: false

Visible evidence descriptor path: docs/planning/v015-p0-s6-visible-readable-evidence.json

## Visible Evidence Items

- Current slice and next locked slice are visible on the /master page.
- Owner approval carried forward from v015-p0-s5 is readable in the evidence panel.
- Planned scaffold status is summarized in plain language.
- Short checker command is visible and copyable from documentation.
- Optional full cumulative audit remains clearly labeled as deep review only.
- No-runtime/no-live-action boundary is readable without opening JSON.
- Evidence ledger records issue count and expected result in plain text.
- Acceptance checklist spells out owner visual review requirements.
- Patch README explains what changed without requiring code inspection.
- Next fallback/error-copy slice remains locked until explicit owner approval.

## Readability Rules

- Use plain owner-readable labels instead of hidden-only metadata.
- Show counts and decisions as simple text.
- Avoid promising release, deploy, push, or automation behavior.
- Keep the normal command short and obvious.
- Keep optional deep audit wording separate from the normal gate.
- Make locked next-slice state visible on /master and in docs.

## Evidence Targets

- apps/master-system/web/routes/master/index.html
- docs/evidence/v015-p0-s6-visible-readable-evidence.md
- docs/evidence/v015-p0-s6-visible-readable-evidence-ledger.md
- docs/planning/v015-p0-s6-visible-readable-evidence-map.md
- docs/planning/v015-p0-s6-visible-readable-evidence.json
- docs/ui/v015-p0-s6-master-home-visible-readable-evidence.md
- docs/reviews/v015-p0-s6-visible-readable-evidence-review.md
- docs/smoke/v015-p0-s6-visible-readable-evidence-smoke.md
- docs/progress/v015-p0-s6-evidence.md
- docs/acceptance-tests/v015-p0-s6.md
- docs/dev-prompts/v015-p0-s6.md
- docs/patches/v015-p0-s6-patch-readme.md
- docs/releases/v015-p0-s6-visible-readable-evidence-note.md
- Manifest json/v015-p0-s6-manifest.json
- CLEANUP/changed-files-v015-p0-s6.json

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

## Owner Review Requirement

Thor must inspect the static /master page and run the local short check.

APPROVED: v015-p0-s6 is required before v015-p0-s7 - Add fallback/error copy may start.
