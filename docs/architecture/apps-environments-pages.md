# Apps and Environments Pages

Status: v010-p2-s1 baseline

## Routes

```text
/master/apps
/master/environments
```

## Purpose

These routes create private owner/developer shell pages for future app and environment visibility.

They are shell pages only.

## Apps Page

```text
apps/master-system/web/routes/master/apps/index.html
apps/master-system/route-contracts/apps-route.json
```

The apps page is platform-level, not Roadside-only.

Roadside Market Manager is the first child app in the Market Manager Platform family.

Future apps must keep independent version baselines.

## Environments Page

```text
apps/master-system/web/routes/master/environments/index.html
apps/master-system/route-contracts/environments-route.json
```

The environments page records the approved environment direction:

```text
Development = build/test
Live = approved stable operation only
self-hosted-first / local-backup / cloud-host-future
```

## Private Boundary

```text
MY EYES ONLY
Thor owner/developer only
not public-facing
Thor-approved and owner-gated
```

## Not Built Yet

- live app registry
- child app connections
- live app health checks
- live environment data
- server connections
- restart actions
- deployment controls
- backup execution
- restore execution
- runtime server behavior
- dangerous automation

## Next Slice

```text
v010-p2-s2 — Add backups/restores pages
```
