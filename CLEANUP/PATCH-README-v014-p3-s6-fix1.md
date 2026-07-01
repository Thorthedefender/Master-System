# v014-p3-s6-fix1 Patch README

This patch fixes the one local FAIL from `v014-p3-s6` by correcting PowerShell-unsafe expected text in the active-slice checker.

Apply the patch files over the current `v014-p3-s6` repo, then run:

```cmd
.\scripts\master_system_v014_p3_s6_fix1_check.cmd
```

The original command should also pass after patching:

```cmd
.\scripts\master_system_v014_p3_s6_check.cmd
```

Expected result:

```text
RESULT: PASS
```

No forward progress to `v014-p3-s7` is included in this patch.
