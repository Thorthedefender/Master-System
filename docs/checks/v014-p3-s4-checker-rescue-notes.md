# v014-p3-s4 Checker Rescue Notes

Status: ready for Thor review

Owner approval recorded: APPROVED: v014-p3-s3

Current slice: v014-p3-s4

Next owner-gated slice: v014-p3-s5 - Run final smoke check

## Purpose

This slice documents rescue notes for the Master System checker workflow. It does not build rescue automation. The goal is to recover safely from broken wrappers, stale expectations, local shell problems, corrupted checker files, or noisy deep audits without accidentally editing app code or advancing past an unapproved state.

## Rescue notes

1. If the normal slice checker fails to start, treat the checker itself as the suspect before changing app code.
2. First run the quick active-slice check alias to confirm whether the failure is wrapper-specific.
3. If the wrapper is broken, inspect only the current slice wrapper and the active-slice checker before touching cumulative audits.
4. Use the latest owner-approved full repo zip as the clean rescue baseline.
5. Restore checker scripts from the approved full repo zip if local scripts are corrupted.
6. Do not run or trust a partially edited checker script as final evidence.
7. If PowerShell policy blocks execution, record the policy message and use the .cmd wrapper after policy is corrected locally.
8. If a stale current-slice expectation appears, create a fix slice instead of editing history by hand.
9. If JSON validation fails, identify the exact JSON file before changing broad checker logic.
10. If the full cumulative audit is slow or noisy, do not treat that as a normal slice failure unless Thor intentionally requested the deep audit.
11. Keep failed output, issue count, and command text in evidence before applying a rescue fix.
12. After rescue, rerun the fast active-slice check first, then optionally run the full audit only for deep review.
13. Rescue notes are documentation and do not authorize automated repair tooling.
14. Passing rescue checks does not approve the next slice; Thor approval remains required.

## Rescue decision rule

```text
If the normal active-slice check fails to start or gives suspicious output, isolate the failure source first.
Confirm whether the issue is wrapper-specific, checker-specific, PowerShell-policy-specific, JSON-artifact-specific, or stale-expectation-specific.
Do not change runtime code to satisfy a checker problem.
Do not advance to the next slice until Thor approves the rescued/fixed state.
```

## Checker tier reminder

```text
Normal slice check: fast active-slice validation.
Quick alias: scripts/master_system_quick_check.cmd.
Optional full cumulative smoke audit: scripts/master_system_smoke_check.cmd.
Optional v0.1 foundation audit: scripts/master_system_v01_check.cmd.
```

## Boundary

rescue notes documentation only; no rescue runner, automatic repair, rollback runner, automatic rollback, live checker runner, UI-triggered checker, runtime server/API, command runner, automation, release, deploy, push, or tag.
