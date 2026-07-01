# Patch Instructions - v015-p0-s9

1. Apply this patch over the latest approved v015-p0-s8 repository.
2. Open `apps\master-system\web\routes\master\index.html` directly in a browser for visual review.
3. Run the normal short check:

```cmd
.\scripts\master_system_v015_p0_s9_check.cmd
```

Expected result:

```text
RESULT: PASS
```

This command uses active-slice validation only. The full cumulative smoke audit remains optional deep review only.
