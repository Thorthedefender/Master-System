# Patch Instructions - v013-p1-s4

Apply this patch over the latest approved `v013-p1-s3-fix2` repo state.

## Slice

```text
v013-p1-s4 - Map affected files/routes/docs
```

## Apply

Copy the patch contents into the repo root, allowing files to merge/overwrite.

## Verify

Run:

```cmd
.\scripts\master_system_v013_p1_s4_check.cmd
```

Expected:

```text
RESULT: PASS
```

## Boundary

This patch is static and review-only. It does not build Dev Dashboard runtime, localhost routing, runtime server, API listener, API routes, JavaScript behavior, enabled controls, command runner, live data, automation, release, deployment, push, or tag.
