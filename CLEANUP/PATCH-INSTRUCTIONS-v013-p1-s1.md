# Patch Instructions - v013-p1-s1

Apply this patch over the latest approved `v013-p0-s12` repo state.

## Slice

```text
v013-p1-s1 - Confirm finish static foundation, evidence, smoke checks, rollback notes, and v0.1 lock
```

## Apply

Copy the patch contents into the repo root, preserving folders.

## Verify

```cmd
.\scripts\master_system_v013_p1_s1_check.cmd
```

Expected:

```text
RESULT: PASS
```

## Review

Open the static preview directly:

```text
apps\master-system\weboutes\master\index.html
```

Approval phrase:

```text
APPROVED: v013-p1-s1
```

## Boundary

This patch does not build Dev Dashboard runtime, runtime dashboard behavior, localhost route, runtime server, API listener, API route, JavaScript behavior, enabled controls, command runner, live data, automation, release, deployment, push, or tag.
