# Patch Instructions - v014-p3-s5

1. Apply this patch over the latest approved repo state.
2. Run the normal short check:

```cmd
.\scripts\master_system_v014_p3_s5_check.cmd
```

Expected:

```text
RESULT: PASS
```

3. Inspect `/master` visually.
4. Approve only after review:

```text
APPROVED: v014-p3-s5
proceed to v014-p3-s6
```

Boundary: final smoke-check evidence only; no live checker runner, UI-triggered checker, full cumulative audit as default gate, runtime server/API, command runner, automation, release publish, deploy, push, or tag.
