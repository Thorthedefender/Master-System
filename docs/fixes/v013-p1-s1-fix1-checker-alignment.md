# v013-p1-s1-fix1 - checker alignment

## Problem

The `v013-p1-s1` static checker expected this text in `docs/dev-prompts/v013-p1-s1.md`:

```text
Confirm the static foundation, evidence, smoke checks, rollback/rescue notes, and v0.1 lock after `v013-p0-s12` owner approval
```

The checker used a PowerShell double-quoted string containing Markdown backticks. PowerShell interpreted the backtick before `v013-p0-s12` as an escape instead of a literal Markdown character, so the expected text was corrupted during the check.

## Fix

PowerShell backtick literal issue fixed by changing the expected-text argument to a single-quoted PowerShell string.

## Carry-forward state

- v013-p1-s1 remains the current review slice.
- v013-p0-s12 remains the last owner-approved slice.
- The same owner approval phrase remains: `APPROVED: v013-p1-s1`.
- This fix does not advance to v013-p1-s2.

## Safety boundary

No Dev Dashboard runtime is built.
No runtime dashboard behavior is built.
No localhost route is built.
No runtime server is built.
No API listener is built.
No API route is added.
No JavaScript behavior is added.
No enabled controls are added.
No command runner is added.
No live data is connected.
No automation is enabled.
No release, deployment, push, or tag is performed.
