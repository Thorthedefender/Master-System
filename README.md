# Market Manager Platform — Master System

Status: Planning / repo prep

## Current Linear Development Slice

```text
Current slice: v010-p0-s1
Title: Confirm Market Manager Platform naming rules
Status: Ready for Thor review
Next required action: Run .\scripts\master_system_v010_p0_s1_check.cmd and approve or reject the slice
```

The **Master System** is Thor’s private owner/developer command system for the entire **Market Manager Platform**.

Roadside Market Manager is the first app controlled by it.

## Build Trigger

Master System build work should not begin until:

```text
Roadside Market Manager v0.8.0 completed / approved
```

## Architecture

- Self-hosted-first
- Local-backup
- Cloud-host-future
- API-first
- Server may run on Thor-owned equipment, including the old gaming rig
- Web UI is allowed during early builds
- Windows app is the intended primary client ASAP
- Android app is a future client
- Master System must not become web-only

## Environments

Two required environments:

```text
Development = build/test
Live = operate/control
```

Development may contain unfinished work.  
Live must run approved stable versions only.

## AI Resource Rule

Development AI must be toggleable OFF so it does not consume resources while building.

Master AI and Lab AI are platform-first, but may later support Thor-approved side projects through the Project Registry.

## Watchdog / Alerts

```text
Raspberry Pi 2 = master-edge-node-01
```

The Pi 2 should become the early and long-term first-wave Master System watchdog.

If the Master System goes down, Thor must know.

Master-down detection cannot rely only on the Master System itself.

Alert redundancy should include:

- Master System internal health checks
- Edge watchdog checks
- Windows client-side checks
- Android client-side checks
- Future additional watchdog/check paths where practical

## Roadmap Files

- [`full-roadmap.md`](./full-roadmap.md) — human-readable roadmap
- [`full-roadmap.json`](./full-roadmap.json) — machine-trackable roadmap for future Dev Dashboard use

## Approval

This roadmap becomes approved only when Thor explicitly says:

```text
APPROVED: Master System full roadmap
```

## Current Planning Horizon

```text
v2.0.0 — Mature Platform Command System
```

## Repository Structure

The repo now includes the approved v010-p0-s2 base structure:

```text
apps/
services/
packages/
deploy/
docs/
scripts/
```

Detailed structure documentation:

```text
docs/architecture/repo-structure.md
```

## Documentation

Primary documentation index:

```text
docs/documentation-index.md
```

The documentation set includes architecture, release notes, migrations, acceptance tests, dev prompts, AI planning, planning/deferred items, and progress evidence.
