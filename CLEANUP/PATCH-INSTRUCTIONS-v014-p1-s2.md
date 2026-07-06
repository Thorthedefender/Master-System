# Patch Instructions - v014-p1-s2

Apply this patch to the latest Master System repo after v014-p1-s1 is approved.

## Run

```cmd
.\scripts/master_system_v014_p1_s2_check.cmd
```

Expected:

```text
RESULT: PASS
```

## Scope

- Records APPROVED: v014-p1-s1.
- Moves current review to v014-p1-s2.
- Implements static route/file existence CheckPath assertions for 73 targets.
- Keeps v014-p1-s3 - Add required text checks locked until owner approval.

## Boundary

No live checker runner, UI-triggered checker, route crawler, JSON validity parser, runtime server, API route, JavaScript behavior, command runner, live data, automation, release, deploy, push, or tag is added.
