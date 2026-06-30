# v013-p3-s6 Rollback/Rescue Summary Smoke Check

Run .\scripts\master_system_v013_p3_s6_check.cmd and expect RESULT: PASS.

The check verifies:

```text
static rollback/rescue summary panel visible
rollback/rescue summary document exists
previous static index snapshot exists
current checker command is visible
owner approval phrase is visible
full-roadmap.json records current_slice as v013-p3-s6
full-roadmap.json records last_approved_slice as v013-p3-s5
full-roadmap.json records next_slice as v013-p3-s7 - Record owner decision
Manifest json/v013-p3-s6-manifest.json exists
No root-level v013-p3-s6-manifest.json exists
```

Stop on RESULT: FAIL and make a reviewed fix patch before moving forward.

Passing checks alone does not approve this slice.
