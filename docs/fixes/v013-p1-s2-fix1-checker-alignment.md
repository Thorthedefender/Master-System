# v013-p1-s2-fix1 - Top-Level Checker Alignment

## Purpose

This fix corrects the top-level v0.1 foundation checker used by `v013-p1-s2`.

The `v013-p1-s2` smoke path calls `scripts/master_system_v01_check.ps1`. That checker had a `CheckNotPath` call for the root-level manifest guard, but it did not define the `CheckNotPath` helper.

## Fix

Added the missing `CheckNotPath` helper to:

```text
scripts/master_system_v01_check.ps1
```

The helper verifies that a disallowed root-level slice manifest does not exist. Slice manifests remain under:

```text
Manifest json/
```

## Current slice state

```text
v013-p1-s1 = owner-approved after fix1
v013-p1-s2 = current review slice
next slice = v013-p1-s3 - Define not-allowed work
```

## Safety boundary

This fix does not advance the roadmap and does not build Dev Dashboard runtime, runtime dashboard behavior, localhost routing, runtime server, API listener, API route, JavaScript behavior, enabled controls, command runner, live data connection, automation, release, deployment, push, or tag.
