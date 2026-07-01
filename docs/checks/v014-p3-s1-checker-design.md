# v014-p3-s1 Checker Design

Status: ready for Thor review

Owner approval recorded: APPROVED: v014-p2-s7

Current slice: v014-p3-s1

Next owner-gated slice: v014-p3-s2 - Document known false-positive risks

## Design rule

```text
Normal slice checks stay short.
Full cumulative audits stay available, but they are not the default per-slice gate.
```

## Checker tiers

```text
1. Slice wrapper command: scripts/master_system_v014_p3_s1_check.cmd
2. Active-slice checker: scripts/master_system_active_slice_check.ps1
3. Quick checker alias: scripts/master_system_quick_check.cmd
4. Optional full cumulative smoke audit: scripts/master_system_smoke_check.cmd
5. Optional v0.1 foundation audit: scripts/master_system_v01_check.cmd
```

## Active-slice checker responsibilities

```text
Validate current roadmap metadata.
Validate current slice artifact existence.
Validate current slice evidence text.
Validate short-check wiring.
Validate stale expectation absence for the active slice.
Validate safety/no-runtime boundaries.
Return one final RESULT line.
```

## Full cumulative audit responsibilities

```text
Remain available for intentional deep review.
Preserve historical proof coverage.
Not run as the normal per-slice command.
Not block daily slice cadence unless Thor intentionally requests the deep audit.
```

## Stale expectation rule

```text
Current-state assertions must move with the active slice.
Historical slice evidence should be preserved as historical snapshots.
Do not make every old slice's current-state assertion part of the normal gate.
```

Boundary: This slice documents checker design only. It does not rewrite the checker implementation, run a live checker from the UI, parse logs at runtime, write runtime logs, rewrite files at runtime, add a runtime route/server/API, add JavaScript behavior, add a command runner, connect live data, enable automation, publish a release, deploy, push, or tag.
