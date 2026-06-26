
# v012-p2-s8 Master Home Error / Offline Copy

Status: v012-p2-s8 baseline

Classification: MY EYES ONLY

Audience: Thor owner/developer only

## Slice

```text
v012-p2-s8 - Add error/offline copy
```

## Purpose

This slice adds static error/offline copy to the Master System Home page.

The purpose is to make the UI fail closed and explain boundaries before live wiring exists.

This slice does not detect real offline state.

This slice does not add JavaScript.

This slice does not connect live data.

## Target

```text
Master System Home
```

## Route

```text
/master
```

## File Changed

```text
apps/master-system/web/routes/master/index.html
```

## What Was Added

The `/master` page now includes an offline/error copy panel with:

```text
Offline Mode
Data Unavailable
Action Blocked
```

The panel includes:

```text
data-error-offline-copy="static-review-only"
```

## Safety Boundary

The error/offline copy is visible code, but it is not live detection.

The copy has no JavaScript.

The copy has no runtime checks.

The copy has no API calls.

The copy has no live data.

The copy has no database connection.

The copy has no enabled controls.

The copy has no automation.

The copy has no AI execution.

## Review Strings

The scaffold intentionally includes these review strings:

```text
Offline / error copy preview
data-error-offline-copy
static-review-only
Offline Mode
Data Unavailable
Action Blocked
fail closed
No live data is connected.
Controls remain disabled.
No command, restart, AI, automation, or deployment action is available.
```

## Not Built In This Slice

No visual inspection checklist is added in this slice.

No JavaScript is added in this slice.

No runtime offline detection is added in this slice.

No runtime router is built in this slice.

No runtime server is built in this slice.

No API listener is built in this slice.

No API route is added in this slice.

No API write is added in this slice.

No command runner is added in this slice.

No live data is connected in this slice.

No database is built in this slice.

No database write is built in this slice.

No auth runtime is built in this slice.

No automation is enabled in this slice.

No automation is created in this slice.

No automation is run in this slice.

No dangerous automation is built in this slice.

No AI execution is built in this slice.

No service restart is built in this slice.

No self-healing is built in this slice.

No Git tag is created in this slice.

No release is published in this slice.

No GitHub push is performed in this slice.

No deployment is performed in this slice.

## Static Preview

After applying this patch, the page can be opened directly in a browser:

```text
apps\master-system\web\routes\master\index.html
```

## Next Step

```text
v012-p2-s9 - Add visual inspection checklist
```
