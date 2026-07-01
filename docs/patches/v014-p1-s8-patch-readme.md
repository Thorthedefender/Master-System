# Patch README - v014-p1-s8

Apply this patch after v014-p1-s7 is approved.

Primary command:

```cmd
.\scripts\master_system_v014_p1_s8_check.cmd
```

Expected result:

```text
RESULT: PASS
```

The normal slice command is intentionally short. It validates the active slice, stale checker expectation boundary, required p1-s8 artifacts, and no-runtime safety boundaries. It does not call the full cumulative smoke audit.

Full cumulative audit remains available:

```cmd
.\scripts\master_system_smoke_check.cmd
```

Use the full audit only for intentional deeper review because it contains thousands of historical assertions.
