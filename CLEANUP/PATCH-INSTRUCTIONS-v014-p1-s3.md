# Patch Instructions - v014-p1-s3

Apply this patch to the latest Master System repo after v014-p1-s2 is approved.

## Run

```cmd
.\scripts/master_system_v014_p1_s3_check.cmd
```

Expected:

```text
RESULT: PASS
```

## Scope

- Records APPROVED: v014-p1-s2.
- Moves current review to v014-p1-s3.
- Implements static README/foundation CheckText assertions for 24 targets.
- Keeps v014-p1-s4 - Add JSON validity checks locked until owner approval.

## Boundary

No live checker runner, UI-triggered checker, README parser, roadmap parser, route crawler, JSON validity parser, runtime server, API route, JavaScript behavior, command runner, live data, automation, release, deploy, push, or tag is added.
