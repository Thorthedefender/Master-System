# Platform-Level Naming Confirmation

Status: v011-p0-s3 baseline

Classification: MY EYES ONLY

Audience: Thor owner/developer only

## Slice

```text
v011-p0-s3 - Confirm platform-level naming
```

## Purpose

This slice confirms the platform-level naming hierarchy for the Master System and Market Manager Platform.

This is a naming confirmation and checker slice only.

This slice does not rename files.

This slice does not rewrite existing documentation.

This slice does not change scope.

This slice does not build runtime behavior.

## Confirmed Naming Hierarchy

The correct hierarchy is:

```text
Market Manager Platform
  Master System
    Master Console
    Dev Console
    Master AI
    Lab AI
  Apps
    Roadside Market Manager
    future vendor portal
    future supplier portal
    future customer app
    future apps
```

## Confirmed Platform Terms

Use these names consistently:

```text
Market Manager Platform
Master System
Master Console
Dev Console
Master AI
Lab AI
Roadside Market Manager
```

## Confirmed Meaning

Market Manager Platform is the overall platform/family name.

Master System is platform-level, not Roadside-only.

Master System is Thor's private owner/developer-only command system for the Market Manager Platform.

Roadside Market Manager is the first app inside the Market Manager Platform family.

Roadside Market Manager is not the whole platform.

Future apps start with their own version tracks and do not inherit Roadside Market Manager's version number.

Master Console means platform control and operation.

Dev Console means platform development tracking, evidence, prompts, blockers, and owner-gated progress.

Master AI means planned owner-approved AI proposal/support behavior.

Lab AI means planned testing/proof/review behavior before owner approval.

## Terms To Avoid

Avoid using Roadside Market Manager as the name of the whole platform.

Avoid using Master System as a customer-facing product name.

Avoid describing Master System as public-facing.

Avoid describing Master System as Roadside-only.

Avoid implying that Master AI or Lab AI currently executes work.

Avoid implying that placeholders are live runtime behavior.

Avoid implying that v0.1.0 has been released.

## Confirmation Result

Platform-level naming confirmed.

No naming fixes are applied in this slice.

No documentation rewrites are applied in this slice.

No file renames are applied in this slice.

No scope changes are applied in this slice.

No phase extension is approved by this slice.

## Release Boundary

v0.1.0 is not released in this slice.

No Git tag is created in this slice.

No release is published in this slice.

No push to GitHub is performed in this slice.

No deployment is performed in this slice.

## Not Built In This Slice

No naming fixes are applied in this slice.

No file renames are applied in this slice.

No runtime server is built in this slice.

No API listener is built in this slice.

No network call is made in this slice.

No live health check is made in this slice.

No live status check is made in this slice.

No database is built in this slice.

No auth runtime is built in this slice.

No live control actions are built in this slice.

No monitoring runtime is built in this slice.

No alerts are built in this slice.

No AI execution is built in this slice.

No Master AI execution is built in this slice.

No Lab AI execution is built in this slice.

No model calls are built in this slice.

No prompt execution is built in this slice.

No memory writes are built in this slice.

No local model updates are built in this slice.

No edge watchdog runtime is built in this slice.

No service restart is built in this slice.

No self-healing is built in this slice.

No dangerous automation is built in this slice.

## Next Slice

```text
v011-p0-s4 - Confirm no Roadside-only wording
```
