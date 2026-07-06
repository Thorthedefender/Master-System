# Patch Instructions — v015-p3-s4

1. Back up your current Master-System folder.
2. Apply the patch contents into the repository root, preserving folders.
3. Open the static preview:

```text
apps\master-system\web\routes\master\index.html
```

4. Run the normal checker:

```cmd
.\scripts\\master_system_v015_p3_s4_check.cmd
```

Expected:

```text
RESULT: PASS
```

5. Visually confirm the `/master` page shows the v015 Phase 3 roadmap/manifest update panel and that v015-p3-s5 remains locked until owner approval.
