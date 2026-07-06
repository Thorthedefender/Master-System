# v014-p3-s7 Smoke

Status: ready for Thor review

Normal short command:

```cmd
.\scripts\master_system_v014_p3_s7_check.cmd
```

Expected:

```text
RESULT: PASS
```

The command uses active-slice validation and does not run the full cumulative audit by default.

Optional deep audit:

```cmd
.\scripts\master_system_smoke_check.cmd
```

The optional deep audit is intentionally not the normal per-slice gate.
