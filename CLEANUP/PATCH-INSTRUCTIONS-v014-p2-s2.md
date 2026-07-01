# PATCH INSTRUCTIONS - v014-p2-s2

1. Apply this patch to the latest v014-p2-s1 repo state.
2. Open `apps\master-system\web\routes\master\index.html` directly in a browser.
3. Confirm the v014 Phase 2 FAIL-results review/fix evidence panel is visible.
4. Run the short check:

```cmd
.\scripts\master_system_v014_p2_s2_check.cmd
```

Expected result:

```text
RESULT: PASS
```

Do not run release, deploy, push, tag, command-runner, browser checker, automatic fix runner, runtime rewrite, or automation behavior from this patch.
