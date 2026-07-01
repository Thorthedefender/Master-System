# PATCH INSTRUCTIONS — v015-p3-s1

1. Apply this patch over the current Master-System repo after `APPROVED: v015-p2-s9`.
2. Inspect `apps/master-system/web/routes/master/index.html`.
3. Run:

```cmd
.\scripts\master_system_v015_p3_s1_check.cmd
```

Expected result:

```text
RESULT: PASS
```

Do not run release, deploy, push, tag, runtime checker, rollback, rescue, or automation commands as part of this slice.
