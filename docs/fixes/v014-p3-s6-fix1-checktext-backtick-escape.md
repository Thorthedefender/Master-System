# v014-p3-s6-fix1 — Active-slice CheckText backtick escape fix

## Problem

Thor's local run of `scripts/master_system_v014_p3_s6_check.cmd` returned:

```text
RESULT: FAIL (1 issue(s))
```

The failure was not a roadmap, UI, manifest, or evidence-content failure. The active-slice checker contained a PowerShell double-quoted string with markdown backticks:

```powershell
"Final FAIL results to fix: `0`"
```

In PowerShell, the backtick is an escape character. The trailing backtick before the closing quote caused the expected text to be parsed incorrectly, producing the malformed missing-text needle shown in the local log.

## Fix

The checker expectation and the matching evidence ledger text now avoid markdown backticks for the two affected values:

```text
Final FAIL results to fix: 0
Code fix required: false
```

This keeps the check plain, stable, and PowerShell-safe.

## Scope

- This is a fix for `v014-p3-s6` only.
- `v014-p3-s7` remains locked.
- No release, deploy, push, tag, automation, runtime route, API route, command runner, or live checker runner was added.
- The normal check remains short and uses the active-slice checker.
- The full cumulative audit remains optional deep review only.

## Owner rerun

Run either command after applying this fix:

```cmd
.\scripts\master_system_v014_p3_s6_fix1_check.cmd
```

or rerun the original command:

```cmd
.\scripts\master_system_v014_p3_s6_check.cmd
```

Expected result:

```text
RESULT: PASS
```
