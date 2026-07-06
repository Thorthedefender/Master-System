# PATCH INSTRUCTIONS v014-p1-s9

1. Apply the patch files into the Master System repo.
2. Open the static `/master` page for visual owner review.
3. Run the short current-slice check:

```cmd
.\scripts\master_system_v014_p1_s9_check.cmd
```

Expected result:

```text
RESULT: PASS
```

The full cumulative audit remains available at `.\scripts\master_system_smoke_check.cmd`, but it is not the normal per-slice command.
