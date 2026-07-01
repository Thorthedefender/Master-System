# v015-p3-s6 Manual Rescue Summary

This is a manual-only rescue reference for v015-p3-s6.

## Use this when

- The `/master` visual result is rejected.
- The local checker returns `RESULT: FAIL`.
- The roadmap or manifest appears misaligned.
- The owner gate accidentally appears to advance without explicit approval.

## Manual rescue checklist

1. Stop slice progress.
2. Do not approve v015-p3-s6.
3. Keep the failed working copy available for inspection.
4. Restore or compare against `docs/ui/v015-p3-s6-master-home-previous-index-snapshot.html.txt` if the static page is the issue.
5. Verify `CLEANUP/changed-files-v015-p3-s6.json` before touching files.
6. Re-run `.\scripts\master_system_v015_p3_s6_check.cmd` after the fix patch is applied.
7. Continue only after Thor gives `APPROVED: v015-p3-s6`.

## Non-goals

No automated rollback, rescue runner, restore runner, file overwrite tool, background job, runtime server, API route, live checker runner, or owner-gate bypass is created by this slice.
