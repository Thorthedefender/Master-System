# v014-p2-s5 release-note update smoke

Run the normal short current-slice check:

```cmd
.\scripts\master_system_v014_p2_s5_check.cmd
```

Expected:

```text
RESULT: PASS
```

Recorded release-note update entry:

```text
Command: .\scripts\master_system_v014_p2_s5_check.cmd
Expected result: RESULT: PASS
Release-note update item count: 12
Recorded active-slice issue count: 0
Sandbox PowerShell available: false
Sandbox checker-emulation passed: true
Local owner rerun required: true
Release published: false
Deployment performed: false
GitHub push performed: false
Git tag created: false
```

This command uses the fast active-slice validation path. It does not run the full cumulative smoke audit.

Optional deep audit, only when intentionally requested:

```cmd
.\scripts\master_system_smoke_check.cmd
```
