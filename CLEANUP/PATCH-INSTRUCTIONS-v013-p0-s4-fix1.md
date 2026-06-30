# Patch Instructions - v013-p0-s4-fix1

Apply this patch over the repo state that already has `v013-p0-s4` applied.

## What this fixes

- Fixes the PowerShell checker string where Markdown backticks made `apps/...` become a bad escaped string during the check.
- Adds the missing `CheckNotPath` helper before the smoke checker uses it.

## What this does not do

- Does not approve v013-p0-s4.
- Does not begin v013-p0-s5.
- Does not build a Dev Dashboard runtime.
- Does not add localhost routing, API routes, JavaScript behavior, enabled controls, live data, command execution, automation, deployment, release, push, or tag behavior.

## Run

```cmd
.\scripts\master_system_v013_p0_s4_check.cmd
```

Expected:

```text
RESULT: PASS
```

Optional fix wrapper:

```cmd
.\scripts\master_system_v013_p0_s4_fix1_check.cmd
```

## Approval after review

```text
APPROVED: v013-p0-s4
```
