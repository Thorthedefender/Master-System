# Versioning Rules

Status: v010-p0-s4 baseline

The Master System uses linear, owner-gated development.

## Version Layers

```text
Major roadmap version  -> v0.1.0, v0.2.0, v1.0.0, v2.0.0
Feature dev cycle     -> v0.1.1, v0.1.2, v0.2.7, v1.1.8
Phase                 -> p0, p1, p2
Slice                 -> s1, s2, s3
```

## Slice ID Format

```text
v010-p0-s1 = v0.1.0, Phase 0, Slice 1
v027-p0-s3 = v0.2.7, Phase 0, Slice 3
v118-p0-s4 = v1.1.8, Phase 0, Slice 4
v206-p0-s2 = v2.0.6, Phase 0, Slice 2
```

## Linear Development Rule

Only the next approved slice may be worked.

A future slice may be planned, but it must not be built early.

## Current Approved State

```text
Approved:
- v010-p0-s1
- v010-p0-s2
- v010-p0-s3

Current:
- v010-p0-s4

Next:
- v010-p0-s5
```

## App Version Rule

Roadside Market Manager keeps its own app version track.

Future Market Manager Platform apps must start at their own independent baselines.

They must not inherit Roadside Market Manager version numbers.

## Side Project Rule

Side projects are not Market Manager Platform child apps.

Side projects must use the future Project Registry and must be Thor-approved before active support.
