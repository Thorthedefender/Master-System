# Planning

Start here for draft PR37: [scope and workstreams](PR37-master-ai-hardening.md) and [canonical status ledger](pr37/README.md). Implementation and validation remain separate; no formal acceptance is implied.

## PR37 review evidence navigation

Use these records to distinguish work submitted, tests run, and acceptance still outstanding. These are links to separate evidence, not additive test totals or a release decision.

| Review area | Evidence | Limit |
|---|---|---|
| Open blockers and prerequisites | [PR37 blocker register](pr37/BLOCKER_REGISTER.md) | Pending scope and evidence; not acceptance. |
| Transaction status and scope | [Canonical ledger](pr37/README.md), [read-only ledger report and snapshot rules](pr37/LEDGER_REPORT.md) | Document agreement, not functionality. |
| Historical local validation | [December 23 local validation record](pr37/LOCAL_VALIDATION_2026-12-23.md), [December 25 registry readiness record](pr37/LOCAL_REGISTRY_READINESS_REPAIR_2026-12-25.md) | Results attach to their recorded input revisions; not a new full-suite result. |
| Brain Center decision/history display | [Decision timeline evidence](../architecture/pr37-decision-timeline.md) | 30 isolated presentation checks; actual browser and independent effects remain unverified. |
| Audit records display | [Audit view evidence](../architecture/pr37-audit-view-evidence.md) | 8 isolated presentation checks, not an audit-store or live-system verification. |
| Dashboard readiness display | [Readiness view evidence](../architecture/pr37-readiness-view-evidence.md) | 7 isolated presentation checks, not host health evidence. |
| Saved local graph layout | [Lineage layout evidence](../architecture/pr37-lineage-layout-evidence.md) | 6 isolated synthetic-storage checks, not a live graph or user-device validation. |
| Shared navigation | [Navigation storage evidence](../architecture/pr37-navigation-storage-evidence.md) | 6 isolated synthetic checks, not actual browser navigation. |

### Review disposition

- The canonical ledger and detailed workstream tables are the authority for submitted and accepted transaction status. Do not infer acceptance from a test total, a commit count or a historical report.
- The browser witness is deferred by the owner; the missing browser executable and unsuccessful approved download are recorded in the decision timeline evidence. No browser checks ran.
- A full current integration run, actual host acceptance and release approval are separate gates. Historical results do not establish the current branch's readiness.
- Keep PR37 review evidence on this existing PR. Subsequent PRs, hosted Actions, production deployment and owner acceptance remain separately gated.

Purpose: Deferred items, future versions, missing features, roadmap notes, and not-approved-yet work.

## Required Content

- Deferred tracker
- Missing feature tracker
- Future version notes
- Project Registry planning
- Client app planning

## Rules

- Documentation in this folder must stay private-owner/developer aligned.
- No documentation may imply the Master System is public-facing.
- No documentation may bypass Thor approval gates.
- No documentation may enable dangerous automation by instruction alone.
- Deferred or placeholder work must be clearly labeled.

## v010-p0-s4 Planning Docs

Roadmap/planning docs added in this slice:

```text
docs/planning/roadmap-index.md
docs/planning/versioning-rules.md
docs/planning/approval-gates.md
docs/planning/missing-deferred-v0.2-plus.md
docs/planning/linear-development.md
```

## v010-p0-s5 Deferred Tracking

Detailed v0.2+ deferred tracking files:

```text
docs/planning/missing-deferred-v0.2-plus.md
docs/planning/missing-deferred-v0.2-plus.json
docs/planning/deferred-item-template.md
docs/planning/future-work-index.md
```

## v010-p0-s6 Phase Lock Planning

Phase lock and next phase planning files:

```text
docs/planning/phase-lock-rules.md
docs/planning/next-phase-preview-v010-p1.md
```

## v010-p1-s6 Phase 1 Lock Planning

Phase 1 lock and next phase planning files:

```text
docs/planning/phase-1-lock-summary.md
docs/planning/next-phase-preview-v010-p2.md
```

## v010-p2-s6 Phase 2 Lock Planning

Phase 2 lock and next phase planning files:

```text
docs/planning/phase-2-lock-summary.md
docs/planning/next-phase-preview-v010-p3.md
```

## v010-p3-s6 Phase 3 Lock Planning

Phase 3 lock and next phase planning files:

```text
docs/planning/phase-3-lock-summary.md
docs/planning/next-phase-preview-v010-p4.md
```
