# Approval Gates

Status: v010-p0-s4 baseline

The Master System cannot advance itself.

Thor approval is required before the next slice starts.

## Required Approval Phrase Pattern

```text
APPROVED: <slice-id>
```

Example:

```text
APPROVED: v010-p0-s4
```

## Slice Completion Rule

A slice is not complete until:

1. Files are created or updated.
2. Check script exists.
3. Check script passes.
4. Evidence file is recorded.
5. Manifest is included.
6. Thor approves the slice.

## Version Completion Rule

A version is not complete until:

1. Required dev cycles complete.
2. Required phases complete.
3. Required slices complete.
4. Smoke checks pass.
5. Evidence is recorded.
6. Deferred items are documented.
7. Dangerous automation rules are verified.
8. Thor approves the version.

## No Silent Advance Rule

The roadmap may show future work.

Future work must not be implemented early unless Thor explicitly approves a scope change.

## Dangerous Automation Rule

Dangerous automation must remain disabled, stubbed, or approval-gated until explicitly approved.

## Live Safety Rule

Live environment changes require extra caution:

- preflight
- backup verification
- health verification
- migration checks
- rollback planning
- Thor approval
