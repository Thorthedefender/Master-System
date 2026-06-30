# Patch Instructions - v013-p0-s6

Slice: v013-p0-s6 - Add visible/readable evidence

Apply this patch over the approved v013-p0-s5 repo state.

## Windows apply

1. Close any editor previewing files from the repo.
2. Extract this zip over the repo root, allowing files to be overwritten.
3. Run the checker:

```cmd
.\scripts\master_system_v013_p0_s6_check.cmd
```

Expected:

```text
RESULT: PASS
```

## Static preview

```text
apps\master-system\web\routes\master\index.html
```

## Approval phrase

```text
APPROVED: v013-p0-s6
```

## Safety boundary

This patch adds static visible/readable evidence only.
It does not add a live evidence feed, Dev Dashboard runtime, localhost route, runtime server, API listener, API route, JavaScript behavior, enabled controls, command runner, live data, automation, release, deployment, push, or tag.
