# Missing / Deferred Tracker — v0.2+

Status: v010-p0-s5 detailed baseline

This tracker records future work that is planned but intentionally not built during the current v0.1 foundation slices.

Machine-trackable tracker:

```text
docs/planning/missing-deferred-v0.2-plus.json
```

## Core Rule

Deferred work must not be silently built early.

## Current Position

```text
Last approved slice: v010-p0-s4
Current slice: v010-p0-s5
Next slice: v010-p0-s6
```

## Deferred Work Table

| ID | Area | Earliest Planned Version | Status | Blocked Until |
|---|---|---:|---|---|
| `defer-v020-live-dashboard` | Live Dashboard | v0.2.0 | deferred | Thor approves v0.2 scope |
| `defer-v023-child-dashboard-hooks` | Child App Dashboard Hooks | v0.2.3 | deferred | Thor approves child dashboard connection contract |
| `defer-v024-ai-signal-contract` | AI Signal Contract | v0.2.4 | deferred | Thor approves AI contract scaffold |
| `defer-v025-edge-heartbeat-scaffold` | Edge Watchdog Heartbeat Scaffold | v0.2.5 | deferred | Thor approves edge heartbeat scaffold |
| `defer-v027-client-access-architecture` | Client Access Architecture | v0.2.7 | deferred | Thor approves client access architecture planning |
| `defer-v030-master-ai` | Master AI | v0.3.0 | deferred | Thor approves Master AI buildout |
| `defer-v040-lab-ai` | Lab AI | v0.4.0 | deferred | Thor approves Lab AI buildout |
| `defer-v050-ai-visualizer` | AI Visualizer | v0.5.0 | deferred | Thor approves AI visual buildout |
| `defer-v060-responsive-ai-loop` | Responsive AI Loop | v0.6.0 | deferred | Thor approves responsive AI loop |
| `defer-v080-alpha-local-link` | Alpha Local Link | v0.8.0 | deferred | Thor approves alpha local link |
| `defer-v117-windows-client-planning` | Windows Client Planning | v1.1.7 | deferred | Thor approves Windows client planning |
| `defer-v118-android-client-planning` | Android Client Planning | v1.1.8 | deferred | Thor approves Android client planning |
| `defer-v127-windows-client-baseline` | Windows Client Baseline | v1.2.7 | deferred | Thor approves Windows client baseline |
| `defer-v146-redundant-alert-paths` | Redundant Alert Paths | v1.4.6 | deferred | Thor approves redundant alert path implementation planning |
| `defer-v147-android-client-baseline` | Android Client Baseline | v1.4.7 | deferred | Thor approves Android client baseline |
| `defer-v130-controlled-update-execution` | Controlled Update Execution | v1.3.0 | deferred | Thor approves controlled update execution |
| `defer-v116-project-registry-visibility` | Project Registry Visibility | v1.1.6 | deferred | Thor approves Project Registry visibility planning |
| `defer-v126-project-registry-baseline` | Project Registry Baseline | v1.2.6 | deferred | Thor approves Project Registry baseline |

## Critical Alert Requirements

The following alert requirements are approved as architecture and planning, but runtime implementation is deferred.

### Master System Down

```text
Severity: high-priority
Requirement: If the Master System goes down, Thor must know.
```

Master-down detection must not rely only on the Master System itself.

Required planned detection redundancy:

- Master System internal checks
- Raspberry Pi 2 / master-edge-node-01 watchdog checks
- Windows client-side checks
- Android client-side checks
- Future additional watchdog paths where practical

### Child App Server Down

```text
Severity: push-alert
Requirement: If a monitored child app server goes down, Thor should receive an alert.
```

Monitoring should come from the Master System when available.

### Alert Redundancy

No critical alert should rely on only one detection path or one delivery path.

Runtime push notifications are not built in v010-p0-s5.

## Watchdog Requirement

```text
Raspberry Pi 2 = master-edge-node-01
Role: early and long-term first-wave Master System watchdog
```

The Pi 2 should pair with a small battery/UPS that powers the router and Pi 2 long enough to detect Master server outage and push first-wave notification.

Runtime watchdog service implementation is deferred.

## Safety Notes

- No runtime monitoring is added in this slice.
- No push notification runtime is added in this slice.
- No AI execution is added in this slice.
- No dangerous automation is enabled in this slice.
