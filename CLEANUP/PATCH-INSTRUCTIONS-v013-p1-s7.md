# v013-p1-s7 Patch - Add fallback/error copy

Apply this patch over the approved `v013-p1-s6` repo state.

## Apply

Copy the contents of this patch folder into the repo root and overwrite existing files when prompted.

## Verify

```cmd
.\scripts\master_system_v013_p1_s7_check.cmd
```

Expected:

```text
RESULT: PASS
```

## Review

Static preview:

```text
apps\master-system\web\routes\master\index.html
```

Approval phrase:

```text
APPROVED: v013-p1-s7
```

## Boundary

This patch adds static fallback/error copy only.

It does not add live retry behavior, reload behavior, polling behavior, runtime error handling, live evidence feed, Dev Dashboard runtime, runtime dashboard behavior, localhost routing, runtime server, API listener, API route, JavaScript behavior, enabled controls, command runner, live data, automation, release, deployment, push, or tag.
