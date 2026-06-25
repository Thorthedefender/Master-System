# /master/dev Route Shell

Status: v010-p1-s4 baseline

## Route

```text
/master/dev
```

## Purpose

The /master/dev route is the private Dev Console shell for the Master System.

It is where Thor will eventually track development progress, blockers, evidence, child app dashboard links, and approval gates for the Market Manager Platform.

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

The Dev Console shell is platform-level, not Roadside-only.

Roadside Market Manager is the first child app that will eventually be summarized by the Master System.

Future apps must keep independent version baselines.

## Current Implementation

This slice uses a framework-neutral static dev route shell:

```text
apps/master-system/web/routes/master/dev/index.html
```

Route contract:

```text
apps/master-system/route-contracts/dev-route.json
```

## Planned Future Dev Console Areas

The shell lists future areas only:

- Current version placeholder
- Current phase/slice placeholder
- Blockers and bugs placeholder
- Evidence links placeholder
- Child app dashboard hook placeholder
- Deferred tracker placeholder
- Thor approval gate placeholder

## Safety Boundary

The Dev Console may eventually track development.

It must not:

- silently change code
- approve itself
- bypass Thor approval gates
- run dangerous automation
- execute AI changes
- push updates to live systems

## Not Built Yet

- live roadmap tracking
- dynamic progress logic
- child app dashboard connections
- blocker/bug runtime tracking
- evidence link runtime tracking
- API server
- database
- /master/ai
- /master/lab
- watchdog runtime
- push notification runtime
- Master AI execution
- Lab AI execution
- controlled update execution

## Next Slice

```text
v010-p1-s5 — Add private owner/developer-only language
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

## v010-p3-s1 Dev Console Landing Page

The `/master/dev` shell now acts as the Dev Console landing page shell.

It remains static and private.

No live roadmap tracking, dynamic progress data, blocker feeds, evidence feeds, code generation, AI execution, self-approval, push updates, or runtime server behavior is built in this slice.

Next slice:

```text
v010-p3-s2 — Add focus/cycles/modules pages
```
