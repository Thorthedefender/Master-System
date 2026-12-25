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
