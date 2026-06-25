# Master System App

Private owner/developer-only command system for the Market Manager Platform.

This is platform-level, not Roadside-only.

Early access may use a private web UI, but the intended target clients are:

- Windows application on Thor's dev laptop
- Android application as a future access point

## Current Route Shells

```text
/master
```

Current shell file:

```text
apps/master-system/web/routes/master/index.html
```

Current route contract:

```text
apps/master-system/route-contracts/master-route.json
```

## v010-p1-s1 Boundary

This slice creates only the `/master` route shell.

It does not create:

- `/master/dashboard`
- `/master/control`
- `/master/dev`
- runtime server behavior
- Master AI execution
- Lab AI execution
- watchdog runtime
- push notification runtime
- controlled update execution

## v010-p1-s2 Dashboard Route Shell

Current dashboard shell:

```text
/master/dashboard
```

Dashboard shell file:

```text
apps/master-system/web/routes/master/dashboard/index.html
```

Dashboard route contract:

```text
apps/master-system/route-contracts/dashboard-route.json
```

This slice creates the dashboard shell only.

It does not create live status cards, runtime monitoring, alerts, AI state, edge watchdog state, child app connections, control routes, or dev routes.

## v010-p1-s3 Control Route Shell

Current control shell:

```text
/master/control
```

Control shell file:

```text
apps/master-system/web/routes/master/control/index.html
```

Control route contract:

```text
apps/master-system/route-contracts/control-route.json
```

This slice creates the control shell only.

It does not create real controls, live actions, server commands, update execution, migrations, backups, restores, watchdog actions, alerts, AI actions, or dev routes.

## v010-p1-s4 Dev Console Route Shell

Current dev console shell:

```text
/master/dev
```

Dev shell file:

```text
apps/master-system/web/routes/master/dev/index.html
```

Dev route contract:

```text
apps/master-system/route-contracts/dev-route.json
```

This slice creates the dev console shell only.

It does not create live roadmap tracking, dynamic progress logic, child app dashboard hooks, AI state, Lab state, automated code changes, self-approval, alerts, or monitoring runtime.

## v010-p1-s5 Private Owner/Developer Language

All current Master System route shells now carry the standard private boundary language:

```text
MY EYES ONLY
Thor owner/developer only
not public-facing
Thor-approved and owner-gated
```

Policy contract:

```text
apps/master-system/route-contracts/private-access-policy.json
```

Architecture doc:

```text
docs/architecture/private-access-boundary.md
```
