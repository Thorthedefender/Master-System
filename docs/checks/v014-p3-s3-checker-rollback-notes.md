# v014-p3-s3 Checker Rollback Notes

Status: ready for Thor review

Owner approval recorded: APPROVED: v014-p3-s2

Current slice: v014-p3-s3

Next owner-gated slice: v014-p3-s4 - Add rescue notes

## Purpose

This slice documents rollback notes for the Master System checker workflow. It does not build rollback automation. The goal is to make rollback decisions boring, safe, owner-directed, and based on the latest approved repo state.

## Rollback notes

1. Use the previous owner-approved full repo zip as the rollback source of truth.
2. Never roll back from an unapproved review slice unless Thor explicitly directs it.
3. Prefer applying the last approved full repo zip over trying to undo individual files by memory.
4. Keep patch zips as small change sets and full repo zips as clean restore points.
5. If a slice check fails, stop forward progress and create a fix slice before advancing.
6. Do not use the optional full cumulative audit as the default rollback trigger.
7. Record the failed command, exact RESULT line, and issue count before changing files.
8. Preserve failed-slice evidence instead of deleting it during rollback documentation.
9. After rollback, run the fast active-slice check for the restored approved slice first.
10. Run the full cumulative audit only when Thor intentionally requests a deep audit.
11. Do not publish, deploy, push, or tag from a rollback-note slice.
12. Rollback notes are documentation until a later approved implementation slice builds tooling.

## Rollback decision rule

```text
If the normal active-slice check fails, stop forward progress.
Capture the failed command, RESULT line, and issue count.
Decide whether to create a fix slice or restore from the latest owner-approved full repo zip.
Do not advance to the next slice until Thor approves the fixed/restored state.
```

## Checker tier reminder

```text
Normal slice check: fast active-slice validation.
Quick alias: scripts/master_system_quick_check.cmd.
Optional full cumulative smoke audit: scripts/master_system_smoke_check.cmd.
Optional v0.1 foundation audit: scripts/master_system_v01_check.cmd.
```

## Boundary

rollback notes documentation only; no rollback runner, automatic rollback, live checker runner, UI-triggered checker, runtime server/API, command runner, automation, release, deploy, push, or tag.
