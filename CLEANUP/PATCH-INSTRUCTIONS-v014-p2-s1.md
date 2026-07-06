# PATCH INSTRUCTIONS - v014-p2-s1

1. Apply this patch to the latest v014-p1-s9 repo state.
2. Open `apps\master-system\web\routes\master\index.html` directly in a browser.
3. Confirm the v014 Phase 2 smoke-check run evidence panel is visible.
4. Run the short smoke check:

```cmd
.\scripts\master_system_v014_p2_s1_check.cmd
```

Expected result:

```text
RESULT: PASS
```

Do not run release, deploy, push, tag, command-runner, browser checker, or automation behavior from this patch.
