# Patch instructions - v014-p1-s8

1. Apply the patch contents at the repository root.
2. Run the short active-slice checker:

```cmd
.\scripts\master_system_v014_p1_s8_check.cmd
```

Expected:

```text
RESULT: PASS
```

The full cumulative smoke audit remains available with `.\scripts\master_system_smoke_check.cmd`, but it is no longer the normal slice command.
