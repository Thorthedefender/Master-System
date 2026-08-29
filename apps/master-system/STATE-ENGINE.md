# Master State Engine

The State Engine turns the repository itself into live Master state.

## What it does

- Recursively inventories the repository while excluding generated/runtime directories.
- Records every discovered file's path, size, modification time, extension, category, and SHA-256.
- Produces a deterministic manifest hash so two scans can be compared.
- Stores the latest inventory in SQLite.
- Records scan metadata and integrity issues.
- Validates critical Master runtime files and parseable JSON.
- Exposes state through:
  - `GET /api/master/state/scan`
  - `POST /api/master/state/scan`
  - `GET /api/master/state/files`
  - `GET /api/master/state/summary`
- The Command Center exposes `/master/state` so the owner can trigger and inspect a scan.

## Trust model

A scan is **observation**, not proof that an application is healthy or complete. Master records what exists and flags structural issues; deeper runtime checks belong to the Health Engine.

Generated state under `.master-runtime` is excluded from the repository inventory.

## Next extensions

The next State Engine layers should add:

1. Git branch/commit/worktree state.
2. Application/service manifests and dependency graphs.
3. Route/API contract reconciliation.
4. Runtime/container observations.
5. Scan-to-scan change sets.
6. Evidence records tied to concrete checks.
