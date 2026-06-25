# Updates and Releases Pages

Status: v010-p2-s3 baseline

## Routes

```text
/master/updates
/master/releases
```

## Purpose

These routes create private owner/developer shell pages for future update and release visibility.

They are shell pages only.

## Updates Page

```text
apps/master-system/web/routes/master/updates/index.html
apps/master-system/route-contracts/updates-route.json
```

Updates must eventually be:

- Thor-approved
- evidence-based
- reversible where possible
- rollback-aware
- separated across Master System and child app boundaries

## Releases Page

```text
apps/master-system/web/routes/master/releases/index.html
apps/master-system/route-contracts/releases-route.json
```

Releases must preserve independent version tracks.

Roadside Market Manager is the first child app, but it must keep its own version track.

Future apps must start from their own v0.x/v0.1 baselines and must not inherit Roadside version numbers.

## Private Boundary

```text
MY EYES ONLY
Thor owner/developer only
not public-facing
Thor-approved and owner-gated
```

## Not Built Yet

- update execution
- deployment actions
- package installation
- repo writes
- script execution
- live patching
- production changes
- release publishing
- release promotion
- version tagging
- changelog publishing
- production rollout automation
- runtime server behavior
- dangerous automation

## Next Slice

```text
v010-p2-s4 — Add migrations/settings/audit pages
```

## v010-p2-s5 Push Update Boundary

Push updates are disabled and planned only.

No push update execution is built in this slice.

No repo writes are built in this slice.

No deployment automation is built in this slice.

Future push/update actions must be Thor-approved and owner-gated.

Policy contract:

```text
apps/master-system/route-contracts/push-updates-policy.json
```
