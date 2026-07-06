# Patch Instructions - v015-p0-s3

1. Apply the patch to the latest repo that includes v015-p0-s2.
2. Run:

```cmd
.\scripts\master_system_v015_p0_s3_check.cmd
```

3. Confirm:

```text
RESULT: PASS
```

4. Inspect /master visually.
5. Only then approve with:

```text
APPROVED: v015-p0-s3
proceed to v015-p0-s4
```

Do not run release/deploy/push/tag commands as part of this patch.
