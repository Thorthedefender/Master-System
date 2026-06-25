# Do-Not-Touch-Yet Structure

Status: v010-p3-s5 baseline

## Structure File

```text
apps/master-system/dev-data/do-not-touch-yet.json
```

## Structure Contract

```text
apps/master-system/route-contracts/do-not-touch-yet-structure.json
```

## Purpose

The do-not-touch-yet structure is a static private list for recording work areas that must not be built, changed, connected, automated, or activated yet.

It supports the Dev Console deferred-work boundary.

It does not create a live tracker.

## Private Boundary

```text
MY EYES ONLY
Thor owner/developer only
not public-facing
Thor-approved and owner-gated
```

## Safety Boundary

The do-not-touch-yet structure must not:

- create tasks automatically
- change roadmap priority automatically
- mutate roadmap files automatically
- sync issues automatically
- trigger code generation
- execute AI actions
- alter live systems

## Initial Locked Areas

- Runtime server behavior
- Master AI and Lab AI execution
- Push updates and deployment automation
- Public-facing access and non-owner roles
- Live app registry and child app controls

## Not Built Yet

- live do-not-touch tracker
- automatic backlog changes
- task creation
- priority automation
- roadmap mutation
- issue syncing
- code generation
- AI execution
- runtime server behavior
- dangerous automation

## Next Slice

```text
v010-p3-s6 — v0.1 Phase 3 approval lock
```
