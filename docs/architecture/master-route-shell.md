# /master Route Shell

Status: v010-p1-s1 baseline

## Route

```text
/master
```

## Purpose

The /master route is the private entry shell for the Master System.

It represents Thor's private owner/developer command system for the entire Market Manager Platform.

## Visibility

```text
Private owner/developer-only
```

The route is not for:

- customers
- vendors
- suppliers
- employees
- clients
- outside users

## Scope

The Master System is platform-level.

Roadside Market Manager is the first child app controlled by it.

The Master System must not be treated as Roadside-only.

## Current Implementation

This slice uses a framework-neutral static route shell:

```text
apps/master-system/web/routes/master/index.html
```

Route contract:

```text
apps/master-system/route-contracts/master-route.json
```

## Not Built Yet

- `/master/dashboard`
- `/master/control`
- `/master/dev`
- `/master/ai`
- `/master/lab`
- API server
- database
- live auth
- watchdog runtime
- push notification runtime
- Master AI execution
- Lab AI execution
- controlled update execution

## Next Slice

```text
v010-p1-s2 — Create /master/dashboard route shell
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
