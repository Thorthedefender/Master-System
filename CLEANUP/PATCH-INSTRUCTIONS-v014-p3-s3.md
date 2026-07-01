# Patch Instructions - v014-p3-s3

1. Apply this patch over the latest approved repo state.
2. Run the normal short check:

```cmd
.\scripts\master_system_v014_p3_s3_check.cmd
```

Expected:

```text
RESULT: PASS
```

3. Inspect `/master` visually.
4. Approve only after review:

```text
APPROVED: v014-p3-s3
proceed to v014-p3-s4
```

Boundary: rollback notes documentation only; no rollback runner, automatic rollback, live checker runner, UI-triggered checker, runtime server/API, command runner, automation, release, deploy, push, or tag.
