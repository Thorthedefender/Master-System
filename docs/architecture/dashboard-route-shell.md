# /master/dashboard Route Shell

Status: v010-p1-s2 baseline

## Route

```text
/master/dashboard
```

## Purpose

The /master/dashboard route is the private dashboard shell for the Master System.

It is where Thor will eventually see platform-level status for the Market Manager Platform.

## Visibility

```text
Private owner/developer-only
```

This dashboard is not for:

- customers
- vendors
- suppliers
- employees
- clients
- outside users

## Scope

The dashboard is platform-level, not Roadside-only.

Roadside Market Manager is the first child app that will eventually be summarized by the Master System.

Future child apps must keep independent version baselines.

## Current Implementation

This slice uses a framework-neutral static dashboard route shell:

```text
apps/master-system/web/routes/master/dashboard/index.html
```

Route contract:

```text
apps/master-system/route-contracts/dashboard-route.json
```

## Planned Future Dashboard Areas

The shell lists future areas only:

- Master System health placeholder
- Child app status placeholder
- Environment status placeholder
- Edge watchdog status placeholder
- Alert status placeholder
- AI status placeholder

## Not Built Yet

- live dashboard data
- monitoring runtime
- alert delivery
- child app dashboard connections
- API server
- database
- /master/control
- /master/dev
- /master/ai
- /master/lab
- watchdog runtime
- push notification runtime
- Master AI execution
- Lab AI execution
- controlled update execution

## Next Slice

```text
v010-p1-s3 — Create /master/control route shell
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
