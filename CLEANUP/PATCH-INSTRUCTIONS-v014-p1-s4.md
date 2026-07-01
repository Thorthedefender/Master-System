# Patch Instructions - v014-p1-s4

Apply after owner approval of v014-p1-s3.

1. Extract the patch zip at the repository root.
2. Run:

```cmd
.\scripts\master_system_v014_p1_s4_check.cmd
```

3. Expect:

```text
RESULT: PASS
```

4. Open the static preview:

```text
apps\master-system\web\routes\master\index.html
```

5. Owner approval phrase after inspection:

```text
APPROVED: v014-p1-s4
proceed to v014-p1-s5
```

Boundary: no live checker runner, UI-triggered checker, route crawler, README parser, roadmap parser, runtime JSON rewrite, API route, command runner, automation, release, deploy, push, or tag is added.
