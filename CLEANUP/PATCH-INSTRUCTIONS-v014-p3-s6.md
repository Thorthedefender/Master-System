# PATCH INSTRUCTIONS - v014-p3-s6

Apply this patch after `APPROVED: v014-p3-s5`.

1. Copy the patch contents into the Master System repo root.
2. Run the normal short check:

```cmd
.\scripts\master_system_v014_p3_s6_check.cmd
```

Expected:

```text
RESULT: PASS
```

3. Inspect the static `/master` page.
4. Approve only after owner review:

```text
APPROVED: v014-p3-s6
proceed to v014-p3-s7
```

This patch does not publish a release, deploy, push, tag, start a server, or run an automatic fix runner.
