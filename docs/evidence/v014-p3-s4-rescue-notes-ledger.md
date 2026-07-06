# v014-p3-s4 Rescue Notes Ledger

Rescue note item count: 14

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

Rescue runner built: false

Automatic repair built: false

Rollback runner built: false

Latest approved slice before this work: v014-p3-s3

Next locked slice: v014-p3-s5 - Run final smoke check
