# Master System Docker Runtime

## Start

```bash
docker compose up --build
```

Open `http://localhost:8000/master`.

State is persisted in the `master_state` Docker volume. The container turns the existing route contracts, dev-data, roadmap, and documentation tree into a live local command center.

## Functional now

- Live route registry generated from the existing `/master/*` route tree.
- Contract inventory from `apps/master-system/route-contracts`.
- Roadmap/state inspection from the existing roadmap files.
- Do-not-touch policy surfaced as live protected areas.
- Persistent SQLite audit log for owner decisions.
- Persistent proposal drafts.
- Persistent development task queue.
- Persistent notes/settings foundation.
- Local state backups.
- AI boundary/review information surfaced live.
- Documentation inventory.
- Health endpoint and Docker healthcheck.

## Intentionally gated

The container does not execute arbitrary shell commands, deploy, push/tag Git, call external AI models, execute generated code, alter live systems, or self-approve. Those capabilities need separate owner-approved implementations with explicit preflight/canary/rollback controls.
