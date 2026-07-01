# v014-p1-s8 smoke check

Run:

```cmd
.\scripts\master_system_v014_p1_s8_check.cmd
```

Expected:

```text
RESULT: PASS
```

This command uses the fast active-slice validation path. It does not call the full cumulative smoke audit.

The full cumulative audit is still available as:

```cmd
.\scripts\master_system_smoke_check.cmd
```

Use the full cumulative audit only when intentionally doing a deeper repository audit.

Boundary: No live checker runner, UI-triggered checker, checker log parser, runtime route/server/API, JavaScript behavior, command runner, live data, automation, release, deploy, push, or tag is added.
