
# v012-p2-s9-fix3 Roadmap Expansion and README Purpose Correction

Status: fix-only patch

## Issue

Thor correctly identified two problems:

1. `full-roadmap.md` and `full-roadmap.json` did not clearly show the approved expansion model discussed earlier.
2. `README.md` had drifted into slice/update notes and no longer reflected the original purpose of a README.

## Fix

This patch corrects both problems.

### Roadmap Fix

`full-roadmap.md` and `full-roadmap.json` now explicitly show:

```text
Original roadmap = strategic order
Expanded phases and slices = tactical build depth
```

They also show:

```text
v012 / v0.1.2 = static visual foundation and direct file preview
v020 / v0.2.x = read-only localhost route/server boundary
v050 / v0.5.x = safe interaction controls and decision history
v080 / v0.8.x = alpha local link/live-flow testing
v090 / v0.9.x = beta opt-in live testing
v130 / v1.3.x = controlled execution with preflight/canary/rollback evidence
```

The active v012-p2 expanded slice chain is now visible.

The future v020-p0 localhost route/server-boundary phase is now visible.

### README Fix

`README.md` now acts like a README again.

It clearly explains:

```text
what the Master System is
current status
how to preview the static page
what exists now
what does not exist yet
roadmap summary
repository layout
development rules
how to verify
source of truth
```

## Scope

This is a documentation and roadmap-structure fix only.

This does not advance to v012-p2-s10.

This does not build localhost routing.

This does not build a runtime server.

This does not add API routes.

This does not connect live data.

This does not enable automation.

This does not publish a release.

## Correct Current State

```text
current_slice: v012-p2-s9
last_approved_slice: v012-p2-s9
current_status: ready_for_thor_review
approved_expanded_build_depth_roadmap_visible_in_full_roadmap_md: true
approved_expanded_build_depth_roadmap_visible_in_full_roadmap_json: true
readme_project_purpose_restored: true
localhost_route_built: false
runtime_server_built: false
api_route_added: false
automation_enabled: false
```

## Next Step

After this fix passes, continue to:

```text
v012-p2-s10 - Add smoke checks
```


## README Drift Phrase

```text
README.md had drifted into slice/update notes
```
