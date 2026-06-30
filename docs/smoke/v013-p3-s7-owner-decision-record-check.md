# v013-p3-s7 Owner Decision Record Smoke Check

Run .\scripts\master_system_v013_p3_s7_check.cmd and expect RESULT: PASS.

The check verifies:

```text
static owner decision record panel visible
owner decision governance document exists
previous static index snapshot exists
current checker command is visible
owner approval phrase is visible
full-roadmap.json records current_slice as v013-p3-s7
full-roadmap.json records last_approved_slice as v013-p3-s6
full-roadmap.json records next_slice as v013-p3-s8 - Lock phase/version
Manifest json/v013-p3-s7-manifest.json exists
No root-level v013-p3-s7-manifest.json exists
```

Stop on RESULT: FAIL and make a reviewed fix patch before moving forward.

Passing checks alone does not approve this slice.
