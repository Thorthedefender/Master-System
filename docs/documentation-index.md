# Master System Documentation Index

Originally established in v010-p0-s3. This is a navigation index, not release acceptance.

This file indexes the required Master System documentation folders.

## Required Documentation Folders

```text
docs/
  architecture/
  releases/
  migrations/
  acceptance-tests/
  dev-prompts/
  ai/
  planning/
  progress/
```

## Folder Purposes

| Folder | Purpose |
|---|---|
| docs/architecture | System architecture, platform hierarchy, repo structure, client/server boundaries, environments, watchdogs, and safety boundaries |
| docs/releases | Release notes, release locks, approval evidence, version status, and promotion history |
| docs/migrations | Database/data migration planning, execution notes, rollback requirements, and approval evidence |
| docs/acceptance-tests | Slice/version acceptance checklists and smoke check expectations |
| docs/dev-prompts | Approved prompts, build instructions, dev cycle prompts, and owner-gated implementation instructions |
| docs/ai | Master AI, Lab AI, local AI loop, safety gates, resource toggle, and AI governance |
| [docs/planning](planning/README.md) | Deferred items, future versions, missing features, roadmap notes, and not-approved-yet work |
| docs/progress | Slice evidence, smoke logs, owner approvals, implementation notes, and current progress state |

## Browse the full documentation collection

These links cover the top-level documentation directory layout at this revision. Historical evidence, notes, snapshots and release records are retained; they do not establish current readiness or deployment.

- Core/reference: [Architecture](architecture/), [AI](ai/), [Planning](planning/), [Roadmap](roadmap/), [Content](content/), [Maps](maps/), [Routes](routes/), [UI](ui/), [Scaffolds](scaffolds/), [Placeholder pages](placeholder-pages/).
- Development and review records: [Dev prompts](dev-prompts/), [Progress](progress/), [Tracking](tracking/), [Evidence](evidence/), [Reviews](reviews/), [Fixes](fixes/), [Patches](patches/), [Polish](polish/).
- Acceptance records: [Acceptance tests](acceptance-tests/), [Checks](checks/), [Smoke](smoke/), [Validation](validation/), [Confirmations](confirmations/).
- Release and data documentation: [Releases](releases/), [Release gate record](release/MSC-v1.4.0-release-gate.md), [Migrations](migrations/), [Rollback](rollback/), [Rescue](rescue/).
- Other reference collections: [API](api/), [Automation](automation/), [Edge](edge/), [Ingest](ingest/), [Governance](governance/), [Policies](policies/), [Gates](gates/), [Safety](safety/).
- Additional entry points: [MSC ingest overview](MSC-INGEST-NODE-v0.1.md) and [Ingest control-center integration record](MSC-INGEST-CONTROL-CENTER-INTEGRATION.md).

## Documentation Rules

- Master System documentation is private owner/developer documentation.
- Master System documentation must remain platform-level, not Roadside-only.
- Roadside Market Manager may appear as the first child app, not the whole platform.
- Future apps must keep independent version baselines.
- Dangerous automation must remain disabled, stubbed, or approval-gated until explicitly approved.
- Lab AI must remain isolated from production.
- Master AI cannot silently change production or local AI behavior.
- Development AI must be toggleable off.
- Live environment must auto-restart after power outage when hardware allows.
- Raspberry Pi 2 / master-edge-node-01 is the early and long-term first-wave watchdog.
