# PATCH INSTRUCTIONS — v015-p3-s2

1. Apply this patch over the current Master-System repo after `APPROVED: v015-p3-s1`.
2. Inspect `apps/master-system/web/routes/master/index.html`.
3. Run:

```cmd
.\scripts\master_system_v015_p3_s2_check.cmd
```

Expected result:

```text
RESULT: PASS
```

Optional deep-review commands, not required for the normal p3-s2 gate:

```cmd
.\scripts\master_system_smoke_check.cmd
.\scripts\master_system_v01_check.cmd
```

Do not run release, deploy, push, tag, runtime checker, rollback, rescue, or automation commands as part of this slice.
