
# v012-p2-s9-fix1 Roadmap Localhost Route Alignment

Status: fix-only patch

## Issue

Thor correctly identified a roadmap alignment problem.

The assistant explained that real localhost routes such as:

```text
http://localhost:8000/master
http://localhost:8000/master-home
http://localhost:8000/master-console
```

belong to a future runtime/router/server-boundary track.

However, that future track was not clearly represented in the main roadmap.

That creates roadmap drift.

## Fix

This fix-only patch records the future localhost route/server-boundary path directly in the roadmap.

It adds planned roadmap structure for:

```text
v020-p0 - Localhost Route / Server Boundary Planning
```

## Current Static Preview

Current v012-p2 work remains static-file preview:

```text
apps\master-system\web\routes\master\index.html
```

## Future Canonical Localhost Route

The first future localhost route should be:

```text
http://localhost:8000/master
```

## Future Alias Candidates

These may be added later after `/master` is proven:

```text
/master-home
/master-console
/dev-console
```

## Planned Future Phase

```text
v020-p0 - Localhost Route / Server Boundary Planning
```

Planned slices:

```text
v020-p0-s1 - Confirm local route/server boundary
v020-p0-s2 - Choose canonical localhost route
v020-p0-s3 - Add read-only local route scaffold
v020-p0-s4 - Serve /master static page through local dev server
v020-p0-s5 - Add /master-home alias candidate
v020-p0-s6 - Add route smoke check
v020-p0-s7 - Document rollback and no-live-action boundary
v020-p0-s8 - Owner localhost route review gate
```

## Scope

This is a roadmap-alignment fix only.

This does not advance past v012-p2-s9.

This does not build localhost routing.

This does not build a runtime server.

This does not add an API listener.

This does not add API routes.

This does not connect live data.

This does not enable automation.

This does not publish a release.

## Correct Current State

```text
current_slice: v012-p2-s9
last_approved_slice: v012-p2-s9
localhost_route_plan_added_to_roadmap: true
localhost_route_built: false
runtime_server_built: false
api_route_added: false
live_data_connected: false
automation_enabled: false
```

## Next Step

After this fix is applied and checked, continue to:

```text
v012-p2-s10 - Add smoke checks
```
