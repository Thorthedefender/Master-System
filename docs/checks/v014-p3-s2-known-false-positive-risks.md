# v014-p3-s2 Known False-Positive Risks

Status: ready for Thor review

Owner approval recorded: APPROVED: v014-p3-s1

Current slice: v014-p3-s2

Next owner-gated slice: v014-p3-s3 - Add rollback notes

## Purpose

This slice documents known false-positive risks in the Master System checker workflow. The goal is to keep checks useful, short, and owner-readable without reintroducing the 20-minute every-slice audit as the normal path.

## Known false-positive risks

1. stale current-slice metadata expectations
2. historical current-state text required by normal slice checks
3. generated manifest count drift
4. JSON artifact list drift after new evidence files are added
5. path separator and quoted-folder issues on Windows
6. case-sensitive path assumptions across platforms
7. PowerShell version differences for JSON parsing and text encoding
8. absolute repo-root output differences between machines
9. duplicate historical sections that contain old current-state text
10. optional full cumulative audit mistaken for normal slice gate
11. route/file list checks becoming stale when static pages are renamed
12. false missing-text failures from wording-only documentation edits
13. slow cumulative audit timeout misread as functional failure
14. owner approval text missing from generated evidence despite check PASS

## Rules to reduce false positives

```text
Current-state expectations must advance with the active slice.
Historical current-state text should be treated as historical evidence, not a default active gate.
Normal slice checks should validate only the current slice plus critical safety boundaries.
Generated count checks should be avoided unless the count is intentionally locked.
Optional full cumulative audits must remain explicit deep-audit commands.
Strict text checks should target stable phrases, not wording that changes every slice.
```

## Checker tier connection

```text
Normal checker command: scripts/master_system_v014_p3_s2_check.cmd
Fast active-slice checker: scripts/master_system_active_slice_check.ps1
Quick current-slice command: scripts/master_system_quick_check.cmd
Full cumulative audits must remain explicit deep-audit commands.
Optional full cumulative smoke audit: scripts/master_system_smoke_check.cmd
Optional v0.1 foundation audit: scripts/master_system_v01_check.cmd
```

Boundary: This slice documents known false-positive risks only. It does not rewrite checker implementation, add a live checker runner, trigger checks from the UI, parse logs at runtime, write runtime logs, rewrite files at runtime, add a runtime route/server/API, add JavaScript behavior, add a command runner, connect live data, enable automation, publish a release, deploy, push, or tag.
