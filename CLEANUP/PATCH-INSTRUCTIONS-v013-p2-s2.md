# PATCH INSTRUCTIONS - v013-p2-s2

Apply this patch over the approved v013-p2-s1 repo state.

Then run:

```cmd
.\scripts\master_system_v013_p2_s2_check.cmd
```

Expected:

```text
RESULT: PASS
```

Review the static preview:

```text
apps\master-system\weboutes\master\index.html
```

Approval phrase:

```text
APPROVED: v013-p2-s2
```

This patch adds docs existence checks only. It does not add a live checker runner, runtime dashboard behavior, localhost route, runtime server, API route, JavaScript behavior, command runner, live data, automation, release, deployment, push, or tag.
