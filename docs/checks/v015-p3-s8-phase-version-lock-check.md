# v015-p3-s8 Phase/Version Lock Check

Run the normal local check after applying this patch:

```cmd
.\scripts\master_system_v015_p3_s8_check.cmd
```

Expected result:

```text
RESULT: PASS
```

Full cumulative smoke is not the default per-slice gate. It remains available as an optional deep audit:

```cmd
.\scripts\master_system_smoke_check.cmd
```

Passing checks alone does not approve this slice. Thor approval is still required.
