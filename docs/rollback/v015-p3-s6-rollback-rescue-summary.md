# v015-p3-s6 Rollback/Rescue Summary

Slice: v015-p3-s6 - Add rollback/rescue summary

Previous owner-approved slice: v015-p3-s5

Next owner-gated slice: v015-p3-s7 - Record owner decision

Mode: static-v015-p3-rollback-rescue-summary-no-runtime

## Purpose

This summary records how Thor can manually rescue or back out the static v015-p3-s6 page/docs/checker changes if the visual result or local checks are rejected.

## Manual rollback path

1. Stop immediately if any checker returns `RESULT: FAIL`.
2. Do not proceed to v015-p3-s7 until a reviewed fix patch is applied.
3. Restore the previous static page from:

```text
docs/ui/v015-p3-s6-master-home-previous-index-snapshot.html.txt
```

4. Re-run the current checker command:

```cmd
.\scripts\master_system_v015_p3_s6_check.cmd
```

5. Re-run the aggregate smoke checker if needed:

```cmd
.\scripts\master_system_smoke_check.cmd
```

6. Re-run the top-level v0.1 checker if needed:

```cmd
.\scripts\master_system_v01_check.cmd
```

## Manual rescue path

- Keep the latest applied repo folder backed up before replacing files.
- Use the patch changed-files manifest to identify every p3-s6 file touched.
- If only `/master` visual output is wrong, compare the current static page against the previous snapshot before changing other files.
- If roadmap/manifest state is wrong, stop and request a fix patch rather than manually approving the next slice.

## Static rollback scope

```text
No rollback script is executed.
No automatic rollback is built.
No UI file overwrite is built.
No live rescue runner is built.
No automatic recovery is enabled.
No state restore runner is built.
No snapshot restore runner is built.
No runtime route is added.
No API route is added.
No command runner is added.
No JavaScript behavior is added.
No enabled controls are added.
No live data is connected.
No release publish is performed.
No deployment is performed.
No GitHub push is performed.
No Git tag is created.
No automation is enabled.
```

## Owner gate

Passing checks alone does not approve this slice.

Owner approval required: `APPROVED: v015-p3-s6`.
