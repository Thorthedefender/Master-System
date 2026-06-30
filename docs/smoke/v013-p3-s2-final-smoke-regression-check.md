# v013-p3-s2 Smoke Check Notes

v013-p3-s2 runs final static smoke/regression checks before FAIL-result review.

Required local command:

```cmd
.\scripts\master_system_v013_p3_s2_check.cmd
```

Regression commands recorded for owner review:

```cmd
.\scripts\master_system_smoke_check.cmd
.\scripts\master_system_v01_check.cmd
```

Expected result:

```text
RESULT: PASS
```

Passing checks alone does not approve this slice.
Stop on RESULT: FAIL and make a reviewed fix patch before moving forward.
