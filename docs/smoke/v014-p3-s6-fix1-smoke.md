# v014-p3-s6-fix1 Smoke Evidence

Normal fix check command:

```cmd
.\scripts\master_system_v014_p3_s6_fix1_check.cmd
```

Original slice check command, after fix:

```cmd
.\scripts\master_system_v014_p3_s6_check.cmd
```

Expected result:

```text
RESULT: PASS
```

Fix evidence:

- Removed PowerShell-unsafe markdown backticks from the affected active-slice `CheckText` expected values.
- Updated the matching evidence ledger text to plain values.
- Kept the normal checker path short.
- Did not advance to `v014-p3-s7`.
