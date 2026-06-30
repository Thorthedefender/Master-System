# v013-p1-s3-fix2 - Checker Quote Alignment

## Purpose

This fix aligns PowerShell checker string quoting after `v013-p1-s3-fix1` exposed another PowerShell backtick parsing issue.

## Failure observed

The checker expected text was written in a PowerShell double-quoted string while the expected Markdown text contained backticks around `v013-p1-s3`.

PowerShell interpreted the backtick sequence before the letter `v` as an escape, so the checker searched for corrupted text instead of the real evidence text.

## Fix applied

The affected checker expectations now use safe PowerShell string quoting for the Markdown backtick text.

Fixed checker paths:

```text
scripts/master_system_smoke_check.ps1
scripts/master_system_v01_check.ps1
```

## Roadmap state

```text
Current review slice remains: v013-p1-s3
Previous approved slice remains: v013-p1-s2
Next slice remains: v013-p1-s4 - Map affected files/routes/docs
```

## Safety boundary

This fix does not advance the roadmap and does not build Dev Dashboard runtime, runtime dashboard behavior, localhost routing, runtime server, API listener, API route, JavaScript behavior, enabled controls, command runner, live data connection, automation, release, deployment, push, or tag.
