# v014-p1-s9 patch readme

Apply this patch after v014-p1-s8 has passed local review and Thor has approved it.

Run the normal short slice check:

```cmd
.\scripts\master_system_v014_p1_s9_check.cmd
```

Expected:

```text
RESULT: PASS
```

The normal slice command is intentionally short. The full cumulative smoke audit is retained for intentional deep review at `.\scripts\master_system_smoke_check.cmd`, but it is not the default per-slice command.
