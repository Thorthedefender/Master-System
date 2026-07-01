# PATCH INSTRUCTIONS - v015-p0-s11

1. Apply this patch at the Master-System repository root.
2. Open the static preview:

```text
apps\master-system\web\routes\master\index.html
```

3. Run the short active-slice check:

```cmd
.\scripts\master_system_v015_p0_s11_check.cmd
```

Expected result:

```text
RESULT: PASS
```

This patch does not start the owner approval gate or build runtime behavior.
