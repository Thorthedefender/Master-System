# v014-p3-s3 Rollback Notes Ledger

Rollback note item count: 12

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

Rollback runner built: false

Automatic rollback built: false

Latest approved slice before this work: v014-p3-s2

Next locked slice: v014-p3-s4 - Add rescue notes
