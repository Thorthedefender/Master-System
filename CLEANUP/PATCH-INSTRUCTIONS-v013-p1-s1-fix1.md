# Patch Instructions - v013-p1-s1-fix1

Apply this patch over the current `v013-p1-s1` repo state.

This is a checker-alignment fix only. It does not advance to `v013-p1-s2`.

## What it fixes

The `v013-p1-s1` smoke checker used a PowerShell double-quoted string containing Markdown backticks around `v013-p0-s12`. PowerShell interpreted the backtick as an escape, which corrupted the expected text during the check.

This patch changes that expected-text argument to a PowerShell single-quoted string so the Markdown backticks remain literal.

## Run after applying

```cmd
.\scripts\master_system_v013_p1_s1_check.cmd
```

Expected:

```text
RESULT: PASS
```

Optional fix checker:

```cmd
.\scripts\master_system_v013_p1_s1_fix1_check.cmd
```

## Approval phrase after PASS

```text
APPROVED: v013-p1-s1
```
