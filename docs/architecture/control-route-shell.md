# /master/control Route Shell

Status: v010-p1-s3 baseline

## Route

```text
/master/control
```

## Purpose

The /master/control route is the private control shell for the Master System.

It is where Thor will eventually access approved, gated control workflows for the Market Manager Platform.

## Visibility

```text
Private owner/developer-only
```

This route is not for:

- customers
- vendors
- suppliers
- employees
- clients
- outside users

## Scope

The control shell is platform-level, not Roadside-only.

Roadside Market Manager is the first child app that will eventually be controlled by the Master System.

Future apps must keep independent version baselines.

## Current Implementation

This slice uses a framework-neutral static control route shell:

```text
apps/master-system/web/routes/master/control/index.html
```

Route contract:

```text
apps/master-system/route-contracts/control-route.json
```

## Planned Future Control Areas

The shell lists future areas only:

- App registry control placeholder
- Environment control placeholder
- Backup and restore control placeholder
- Release and update control placeholder
- Migration control placeholder
- Audit and settings control placeholder

## Safety Boundary

No real controls are enabled in this slice.

Dangerous automation remains disabled, stubbed, or approval-gated until explicitly approved by Thor.

## Not Built Yet

- real control actions
- live server commands
- update execution
- migration execution
- backup/restore execution
- watchdog actions
- alert delivery
- API server
- database
- /master/dev
- /master/ai
- /master/lab
- Master AI execution
- Lab AI execution
- controlled update execution

## Next Slice

```text
v010-p1-s4 — Create /master/dev route shell
```

## v010-p1-s5 Private Boundary

This route inherits the Master System private access boundary:

```text
MY EYES ONLY
Thor owner/developer only
not public-facing
Thor-approved and owner-gated
```

It is not for customers, vendors, suppliers, employees, clients, outside users, or general operators.
