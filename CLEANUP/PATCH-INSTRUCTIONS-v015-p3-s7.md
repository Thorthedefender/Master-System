# Patch Instructions — v015-p3-s7

Apply this patch to the repo after `APPROVED: v015-p3-s6`.

Then run:

```cmd
.\scripts\master_system_v015_p3_s7_check.cmd
```

Expected result:

```text
RESULT: PASS
```

This patch records the owner decision only. It does not lock the phase/version, publish, deploy, push, tag, build runtime behavior, execute rollback/rescue actions, or start v015-p3-s8 automatically.
