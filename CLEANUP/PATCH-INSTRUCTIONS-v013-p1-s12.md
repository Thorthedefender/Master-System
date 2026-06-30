# Patch Instructions - v013-p1-s12

Apply this patch over the approved v013-p1-s11 repo state.

## Verify

```cmd
.\scripts\master_system_v013_p1_s12_check.cmd
```

Expected result:

```text
RESULT: PASS
```

## Review

Open the static preview directly:

```text
apps\master-system\web\routes\master\index.html
```

Approval phrase after review:

```text
APPROVED: v013-p1-s12
```

## Boundary

This patch does not build runtime dashboard behavior, localhost routing, runtime router, runtime server, API listener, API routes, JavaScript behavior, enabled controls, command runner, live data, automation, release, deployment, push, or tag.
