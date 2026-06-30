# v013-p3-s8 Phase/Version Lock Smoke Check

Run .\scripts\master_system_v013_p3_s8_check.cmd and expect RESULT: PASS.

The check verifies:

```text
static phase/version lock panel visible
phase/version lock governance document exists
previous static index snapshot exists
current checker command is visible
owner approval phrase is visible
full-roadmap.json records current_slice as v013-p3-s8
full-roadmap.json records last_approved_slice as v013-p3-s7
full-roadmap.json records next_slice as v014-p0-s1 - List docs existence checks
full-roadmap.json records v014 prepared locked
Manifest json/v013-p3-s8-manifest.json exists
No root-level v013-p3-s8-manifest.json exists
```

Stop on RESULT: FAIL and make a reviewed fix patch before moving forward.

Passing checks alone does not approve this slice.
