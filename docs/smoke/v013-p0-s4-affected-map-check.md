# v013-p0-s4 Affected Map Smoke Check

Status: ready for Thor run

## What this check proves

v013-p0-s4 maps affected files, routes, and docs before scaffold build work proceeds.

The check verifies required static files, required text anchors, roadmap metadata, manifest metadata, and not-built safety flags.

## Run

```cmd
.\scripts\master_system_v013_p0_s4_check.cmd
```

Expected:

```text
RESULT: PASS
```

## Boundary

This smoke check does not start a server.

This smoke check does not create a localhost route.

This smoke check does not call an API.

This smoke check does not run a command from the UI.

This smoke check does not approve the slice.
