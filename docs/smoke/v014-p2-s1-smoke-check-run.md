# v014-p2-s1 smoke-check run

Run the normal short smoke check:

```cmd
.\scripts\master_system_v014_p2_s1_check.cmd
```

Expected:

```text
RESULT: PASS
```

This command uses the fast active-slice validation path. It does not run the full cumulative smoke audit.

Optional deep audit, only when intentionally requested:

```cmd
.\scripts\master_system_smoke_check.cmd
```
