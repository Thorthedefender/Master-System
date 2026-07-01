# PATCH README - v014-p2-s3

Slice: v014-p2-s3 - Record smoke log

Apply after APPROVED: v014-p2-s2.

Run:

```cmd
.\scripts\master_system_v014_p2_s3_check.cmd
```

Expected:

```text
RESULT: PASS
```

The command uses the fast active-slice validation path. The full cumulative audit remains available as `.\scripts\master_system_smoke_check.cmd` for intentional deep review only.
