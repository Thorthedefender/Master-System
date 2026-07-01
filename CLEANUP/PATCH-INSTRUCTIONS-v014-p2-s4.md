# PATCH INSTRUCTIONS - v014-p2-s4

1. Apply this patch after v014-p2-s3 is approved.
2. Run the normal short acceptance check:

```cmd
.\scripts\master_system_v014_p2_s4_check.cmd
```

Expected:

```text
RESULT: PASS
```

3. Inspect `/master` and confirm the v014 Phase 2 acceptance-checklist evidence panel is visible.
4. Do not run release/update/deploy/push/tag actions from this patch.
