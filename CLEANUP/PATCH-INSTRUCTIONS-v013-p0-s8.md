# PATCH INSTRUCTIONS - v013-p0-s8

Apply this patch over the approved `v013-p0-s7` Master System repo state.

## Steps

1. Extract/copy the patch contents into the repo root, allowing overwrite.
2. Run:

```cmd
.\scripts\master_system_v013_p0_s8_check.cmd
```

Expected:

```text
RESULT: PASS
```

## Review

Open this direct-file static preview:

```text
apps\master-system\web\routes\master\index.html
```

Approval phrase after review:

```text
APPROVED: v013-p0-s8
```

## Boundary

No UI-triggered check runner, acceptance automation, Dev Dashboard runtime, localhost route, runtime server, API route, JavaScript behavior, enabled controls, command runner, live data, automation, release, deployment, push, or tag is added.
