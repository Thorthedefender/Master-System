# v014-p2-s1 patch readme

Apply this patch after v014-p1-s9 has passed local review and Thor has approved it.

Run the normal short smoke check:

```cmd
.\scripts\master_system_v014_p2_s1_check.cmd
```

Expected:

```text
RESULT: PASS
```

The normal smoke command is intentionally short. The full cumulative smoke audit is retained for intentional deep review at `.\scripts\master_system_smoke_check.cmd`, but it is not the default per-slice command.
