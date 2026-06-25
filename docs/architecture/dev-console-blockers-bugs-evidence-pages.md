# Dev Console Blockers, Bugs, and Evidence Pages

Status: v010-p3-s3 baseline

## Routes

```text
/master/dev/blockers
/master/dev/bugs
/master/dev/evidence
```

## Purpose

These routes create private owner/developer Dev Console subpage shells for future development evidence and issue visibility.

They are shell pages only.

## Blockers Page

```text
apps/master-system/web/routes/master/dev/blockers/index.html
apps/master-system/route-contracts/blockers-route.json
```

The blockers page will eventually show development blockers, needed evidence, owner decisions, and safe next actions.

No live blocker feed is built in this slice.

## Bugs Page

```text
apps/master-system/web/routes/master/dev/bugs/index.html
apps/master-system/route-contracts/bugs-route.json
```

The bugs page will eventually show development bugs, reproduction evidence, affected slices, and fix candidates.

No live bug feed is built in this slice.

## Evidence Page

```text
apps/master-system/web/routes/master/dev/evidence/index.html
apps/master-system/route-contracts/evidence-route.json
```

The evidence page will eventually show slice checks, visual confirmations, function tests, manifests, and owner approval links.

No live evidence feed is built in this slice.

## Private Boundary

```text
MY EYES ONLY
Thor owner/developer only
not public-facing
Thor-approved and owner-gated
```

## Safety Boundary

These pages must not:

- silently change development focus
- bypass Thor approval gates
- trigger code changes
- patch bugs automatically
- execute tests automatically
- approve slices automatically
- index private files automatically
- sync external issue trackers automatically
- execute AI repair actions
- alter live systems

## Not Built Yet

- live blocker feeds
- live bug feeds
- live evidence feeds
- issue syncing
- issue tracker syncing
- automated triage
- automated bug fixing
- file indexing
- screenshot parsing
- test log ingestion
- artifact syncing
- automatic approval decisions
- code changes
- test execution
- Master AI execution
- Lab AI execution
- runtime server behavior
- dangerous automation

## Next Slice

```text
v010-p3-s4 — Add prompts/deferred pages
```
