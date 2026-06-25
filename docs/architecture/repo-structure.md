# Master System Repo Structure

Status: v010-p0-s2 structure baseline

This repository is being prepared for the Market Manager Platform — Master System.

The current structure is intentionally scaffolded and safe.

No dangerous automation is enabled in this slice.

## Approved Structure

```text
Master-System/
  apps/
    master-system/
    roadside-market-manager/
    future-vendor-portal/
    future-supplier-portal/
    future-customer-app/

  services/
    api/
    jobs/
    backups/
    sync/
    ai-master-future/
    ai-lab-future/

  packages/
    shared-types/
    shared-config/
    shared-db/
    shared-ui/
    shared-auth/

  deploy/
    local/
    docker/
    linux-server/
    cloud-future/

  docs/
    architecture/
    releases/
    migrations/
    acceptance-tests/
    dev-prompts/
    ai/
    planning/
    progress/

  scripts/
```

## Adaptation Rule

If the repository later uses a framework-specific layout, this structure may be adapted safely.

Working code must not be deleted to force this exact layout.

## Platform Naming Rule

The Master System is Thor's private owner/developer command system for the entire Market Manager Platform.

Roadside Market Manager is the first app controlled by it.

Future apps must start at their own independent version baselines.

## Environment Rule

Two required environments must eventually exist:

```text
Development = build/test
Live = operate/control
```

## Client Access Rule

Initial private web UI is allowed.

The intended target clients are:

- Windows application on Thor's dev laptop
- Android application as a future access point

The Master System must not become web-only.

## AI Resource Rule

Development AI must be toggleable off so it does not consume hardware resources while building.

## Watchdog Rule

Raspberry Pi 2 / master-edge-node-01 should become the early and long-term first-wave Master System watchdog.
