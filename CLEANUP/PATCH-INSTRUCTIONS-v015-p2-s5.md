# Patch Instructions — v015-p2-s5

1. Apply this patch at the Master System repo root.
2. Open the static preview:

```text
apps\master-system\web\routes\master\index.html
```

3. Run the normal short check:

```cmd
.\scripts\master_system_v015_p2_s5_check.cmd
```

Expected result:

```text
RESULT: PASS
```

This command uses active-slice validation only. Full cumulative smoke audit is not run by default. The JSON validity scan is a static file-only parse check and does not run app/runtime code.
