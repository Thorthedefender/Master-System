# v013-p0-s4-fix1 - Checker alignment

Status: ready for Thor review

## Purpose

This fix records a checker-only correction for `v013-p0-s4 - Map affected files/routes/docs`.

Thor's local PowerShell run exposed two checker problems:

1. A Markdown code-tick path was checked inside a PowerShell double-quoted string, which made PowerShell treat `` `a`` as an escape sequence instead of the literal `a` in `apps/...`.
2. `CheckNotPath` was called by the smoke checker before the helper existed.

## Fix Applied

- PowerShell backtick literal fixed by preserving the expected string as a literal checker argument.
- CheckNotPath helper added.
- v013-p0-s4 remains the active review slice.
- v013-p0-s3 remains the last owner-approved slice.

## What This Does Not Do

- No Dev Dashboard runtime is built.
- No scaffold build begins in this fix.
- No localhost route is created.
- No runtime server is built.
- No API listener is built.
- No API route is added.
- No JavaScript behavior is added.
- No enabled controls are added.
- No command runner is added.
- No live data is connected.
- No automation is enabled.
- No release, deploy, push, or tag is performed.

## Expected Verification

```cmd
.\scripts\master_system_v013_p0_s4_check.cmd
```

Expected:

```text
RESULT: PASS
```
