# Market Manager Platform — Master System

[Documentation index and planning navigation](docs/README.md)

## Docker runtime (historical baseline)

The Master System is now a functional self-hosted command center rather than a static collection of route shells.

```bash
docker compose up --build
```

Open **http://localhost:8000/master**.

### What the runtime does

- Serves every existing `/master/*` route through one functional command-center UI.
- Discovers the existing route tree and route contracts at runtime.
- Reads the roadmap, dev-data policies, AI boundary, and documentation inventory from the repository.
- Persists owner decisions, proposals, tasks, notes, settings, and run history in SQLite.
- Creates local backups of persistent Master state.
- Provides Docker health checks and a real `/api/health` endpoint.
- Keeps the existing documentation and contracts as source-of-truth inputs instead of duplicating them into hard-coded UI claims.

### Functional API

- `GET /api/health`
- `GET /api/master/status`
- `GET /api/master/routes`
- `GET /api/master/apps`
- `GET /api/master/contracts`
- `GET /api/master/roadmap`
- `GET /api/master/docs`
- `GET /api/master/dnt`
- `GET /api/master/ai`
- `GET/POST /api/master/decisions`
- `GET/POST /api/master/proposals`
- `GET/POST /api/master/tasks`
- `GET/POST /api/master/notes`
- `GET /api/master/runs`
- `GET/POST /api/master/settings`
- `POST /api/master/backup`

### Persistence

Docker stores runtime state in the `master_state` named volume mounted at `/data`. This keeps application state separate from the repository itself.

### Safety boundary

The runtime intentionally does **not** execute arbitrary shell commands, deploy, push/tag Git, call external AI models, execute AI-generated code, mutate live systems, or self-approve changes. Those are separate capabilities that should only be enabled through explicit owner-approved workflows with preflight, evidence, canary, and rollback controls.

The operating model is now:

```text
repository/docs/contracts
        ↓
  live inspection
        ↓
  Master command center
        ↓
 proposals / tasks / evidence
        ↓
 explicit Thor decision
        ↓
 controlled execution boundary (future)
```

See `DOCKER.md` and `full-roadmap.md` for the architecture and original roadmap.


## Live State Engine

Master now performs a real repository scan and persists the observed inventory in SQLite.

From the Command Center, open **System State** or call:

- `GET /api/master/state/scan` — latest scan and issues
- `POST /api/master/state/scan` — run a fresh scan
- `GET /api/master/state/files` — current file inventory
- `GET /api/master/state/summary` — category/extension/issue summary

Each file receives a SHA-256 digest and a deterministic manifest hash is stored for the scan.
