# v014-p2-s4 acceptance-checklist smoke

Run the normal short current-slice check:

```cmd
.\scripts\master_system_v014_p2_s4_check.cmd
```

Expected:

```text
RESULT: PASS
```

Recorded acceptance-checklist entry:

```text
Command: .\scripts\master_system_v014_p2_s4_check.cmd
Expected result: RESULT: PASS
Acceptance checklist item count: 10
Recorded active-slice issue count: 0
Sandbox PowerShell available: false
Sandbox checker-emulation passed: true
Local owner rerun required: true
```

This command uses the fast active-slice validation path. It does not run the full cumulative smoke audit.

Optional deep audit, only when intentionally requested:

```cmd
.\scripts\master_system_smoke_check.cmd
```
