# v015-p3-s6 — Rollback/Rescue Summary Check

Status: ready for Thor review

## Approval Chain

```text
APPROVED: v015-p3-s5 is recorded.
Current slice: v015-p3-s6
Next owner-gated slice: v015-p3-s7 - Record owner decision
Expected result: RESULT: PASS
```

## Rollback/Rescue Items

- APPROVED: v015-p3-s5 is recorded before rollback/rescue summary work starts.
- v015-p3-s6 is recorded as the current owner-review slice.
- v015-p3-s7 remains locked-next until owner approval.
- The rollback/rescue summary path is recorded under docs/rollback.
- The manual rescue summary path is recorded under docs/rescue.
- The previous /master static index snapshot is preserved for manual reference.
- The normal local checker command is recorded.
- The optional deep smoke checker command is recorded as optional only.
- Manual rollback guidance is documented without executing rollback.
- Manual rescue guidance is documented without building a live rescue runner.
- The /master static preview shows the rollback/rescue summary panel.
- The slice manifest and changed-files manifest are added.


## Verification Rules

- Verify p3-s5 owner approval is recorded.
- Verify p3-s6 is current and ready for Thor review.
- Verify p3-s7 remains locked until owner approval.
- Verify the rollback/rescue summary exists under docs/rollback.
- Verify the manual rescue summary exists under docs/rescue.
- Verify the previous static index snapshot exists.
- Verify README and full-roadmap markdown show the p3-s6 current state.
- Verify full-roadmap.json is valid and contains p3-s6 metadata.
- Verify the /master static preview shows the rollback/rescue summary panel.
- Verify the p3-s6 manifest and changed-files manifest exist and are valid JSON.
- Verify no root-level slice manifest is created.
- Verify no release, deploy, push, tag, runtime route, API, command runner, automation, live data, rollback execution, rescue execution, recovery runner, file restore runner, or owner-gate bypass is built.


## Boundary

This slice adds static rollback/rescue summary evidence only after APPROVED: v015-p3-s5. It does not execute rollback, restore files, overwrite UI files, build automatic recovery, build a live rescue runner, publish a release, build a release package, upload an artifact, deploy, push, tag, build a runtime route, API, server, command runner, shell runner, automation, live checker, UI-triggered checker, browser automation, live data integration, database/schema/cache/storage write, credential handling, owner-gate bypass, or automatic p3-s7 start.

Full cumulative audit is not the default per-slice gate. Use the p3-s6 checker for normal local review and the smoke checker only for optional deep audit.
