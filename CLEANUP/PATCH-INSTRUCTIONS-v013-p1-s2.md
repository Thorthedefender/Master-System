# PATCH INSTRUCTIONS - v013-p1-s2

Apply this patch over the latest approved Master System repo state: v013-p1-s1-fix1.

## Slice

v013-p1-s2 - Define safety boundary

## Apply

Copy the patch contents into the repo root, preserving folders.

## Verify

Run:

```cmd
.\scripts\master_system_v013_p1_s2_check.cmd
```

Expected:

```text
RESULT: PASS
```

## Review

Open the static preview directly:

```text
apps\master-system\web\routes\master\index.html
```

## Approval phrase

```text
APPROVED: v013-p1-s2
```

## Safety boundary

No Dev Dashboard runtime, runtime dashboard behavior, localhost route, runtime server, API listener, API route, JavaScript behavior, enabled controls, command runner, live data, automation, release, deployment, push, or tag is added.
