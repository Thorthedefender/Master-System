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

## v010-p2-s1 Apps and Environments Pages

Current page shells:

```text
/master/apps
/master/environments
```

Shell files:

```text
apps/master-system/web/routes/master/apps/index.html
apps/master-system/web/routes/master/environments/index.html
```

Route contracts:

```text
apps/master-system/route-contracts/apps-route.json
apps/master-system/route-contracts/environments-route.json
```

This slice creates the page shells only.

It does not create live app registry data, child app connections, environment controls, server connections, restart actions, deployments, backups, restores, or automation.

## v010-p2-s2 Backups and Restores Pages

Current page shells:

```text
/master/backups
/master/restores
```

Shell files:

```text
apps/master-system/web/routes/master/backups/index.html
apps/master-system/web/routes/master/restores/index.html
```

Route contracts:

```text
apps/master-system/route-contracts/backups-route.json
apps/master-system/route-contracts/restores-route.json
```

This slice creates the page shells only.

It does not create backup execution, restore execution, rollback execution, storage mounting, database overwrites, file overwrites, production restore actions, disaster recovery automation, or runtime server behavior.

## v010-p2-s3 Updates and Releases Pages

Current page shells:

```text
/master/updates
/master/releases
```

Shell files:

```text
apps/master-system/web/routes/master/updates/index.html
apps/master-system/web/routes/master/releases/index.html
```

Route contracts:

```text
apps/master-system/route-contracts/updates-route.json
apps/master-system/route-contracts/releases-route.json
```

This slice creates the page shells only.

It does not create update execution, deployment actions, package installation, repo writes, script execution, live patching, production changes, release publishing, release promotion, version tagging, changelog publishing, production rollout automation, or runtime server behavior.

## v010-p2-s4 Migrations, Settings, and Audit Pages

Current page shells:

```text
/master/migrations
/master/settings
/master/audit
```

Shell files:

```text
apps/master-system/web/routes/master/migrations/index.html
apps/master-system/web/routes/master/settings/index.html
apps/master-system/web/routes/master/audit/index.html
```

Route contracts:

```text
apps/master-system/route-contracts/migrations-route.json
apps/master-system/route-contracts/settings-route.json
apps/master-system/route-contracts/audit-route.json
```

This slice creates the page shells only.

It does not create migration execution, settings writes, audit runtime, schema changes, database writes, permission changes, AI toggles, event collection, log storage, or runtime server behavior.

## v010-p2-s5 Push Updates Disabled / Planned Only

Push updates are disabled and planned only.

Policy contract:

```text
apps/master-system/route-contracts/push-updates-policy.json
```

Architecture doc:

```text
docs/architecture/push-updates-disabled.md
```

This slice does not create push update execution, repo writes, script execution, deployment automation, live patching, production rollouts, AI-executed updates, self-approved updates, or dangerous automation.
