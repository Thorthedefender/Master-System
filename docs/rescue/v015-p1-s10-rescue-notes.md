# v015-p1-s10 — Rescue Notes

APPROVED: v015-p1-s9 is recorded.

## Manual Rescue Notes

- Rescue starts from the last known good full repo zip when the working tree becomes confusing or corrupted.
- Copy the failed command output into the current chat or evidence file before replacing local files.
- Prefer small fix patches over rewriting a whole phase when only one assertion or text marker is wrong.
- Keep p1-s11 locked until p1-s10 passes locally and receives owner approval.
- When a generated manifest or changed-files list is wrong, regenerate the metadata without changing runtime behavior.
- When JSON fails validation, repair the JSON first before editing visible pages or docs.
- When the /master page fails visual inspection, fix static copy/layout only and do not add live behavior.
- When the short checker becomes slow, stop and verify it is still using active-slice validation only.
- When in doubt, recover from the full repo zip and reapply only the last known good patch sequence.
- No background recovery, automatic rescue, command runner, or live recovery path is allowed in this slice.


## Boundary

No rescue runner is built. No automatic rescue is enabled.
