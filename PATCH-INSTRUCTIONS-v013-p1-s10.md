# PATCH INSTRUCTIONS - v013-p1-s10

Apply this patch over the approved v013-p1-s9 repo state.

## Commands

```cmd
.\scripts\master_system_v013_p1_s10_check.cmd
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

Approve only after visual review and PASS result:

```text
APPROVED: v013-p1-s10
```

## Safety

This patch adds static rollback/rescue notes only. It does not execute rollback scripts, build automatic rollback, add a live rescue runner, overwrite files from the UI, start a server, add API routes, add JavaScript behavior, enable controls, connect live data, enable automation, release, deploy, push, or tag.
