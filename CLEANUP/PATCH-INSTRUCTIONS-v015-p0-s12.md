# PATCH INSTRUCTIONS - v015-p0-s12

1. Apply this patch at the Master-System repository root.
2. Open the static preview:

```text
apps\master-system\web\routes\master\index.html
```

3. Run the short active-slice check:

```cmd
.\scripts\master_system_v015_p0_s12_check.cmd
```

Expected result:

```text
RESULT: PASS
```

This patch opens a static owner approval gate only. It does not approve Phase 0 or start v015-p1.
