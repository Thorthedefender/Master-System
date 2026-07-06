# Patch Instructions - v014-p3-s4

1. Apply this patch over the latest approved repo state.
2. Run the normal short check:

```cmd
.\scripts\master_system_v014_p3_s4_check.cmd
```

Expected:

```text
RESULT: PASS
```

3. Inspect `/master` visually.
4. Approve only after review:

```text
APPROVED: v014-p3-s4
proceed to v014-p3-s5
```

Boundary: rescue notes documentation only; no rescue runner, automatic repair, rollback runner, automatic rollback, live checker runner, UI-triggered checker, runtime server/API, command runner, automation, release, deploy, push, or tag.
