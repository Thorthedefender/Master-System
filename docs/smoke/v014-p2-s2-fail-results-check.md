# v014-p2-s2 FAIL-results check

Run the normal short current-slice check:

```cmd
.\scripts\master_system_v014_p2_s2_check.cmd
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
