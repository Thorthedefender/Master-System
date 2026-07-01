# v014-p2-s4 patch readme

Apply this patch after v014-p2-s3 has passed local review and Thor has approved it.

Run the normal short acceptance check:

```cmd
.\scripts\master_system_v014_p2_s4_check.cmd
```

Expected:

```text
RESULT: PASS
```

The normal command is intentionally short. The full cumulative smoke audit is retained for intentional deep review at `.\scripts\master_system_smoke_check.cmd`, but it is not the default per-slice command.
