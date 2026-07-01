# v015-p0-s6 Visible/Readable Evidence

Status: ready for Thor review

Owner approval recorded: APPROVED: v015-p0-s5

Current slice: v015-p0-s6

Next owner-gated slice: v015-p0-s7 - Add fallback/error copy

## Purpose

This slice adds visible/readable owner evidence for the v015 static foundation lock and the inert planned build increment scaffold.

The evidence is intentionally plain-language and static so Thor can inspect what changed without reading the JSON first.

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

## Checker Decision

Normal v015-p0-s6 check uses the fast active-slice checker.

Full cumulative audit is retained for intentional deep review only.

Passing checks alone does not approve v015-p0-s6.

Thor must approve with: APPROVED: v015-p0-s6.

## Next Locked Candidate

v015-p0-s7 - Add fallback/error copy

v015-p0-s7 does not begin automatically.
