# Dev Console Landing Page

Status: v010-p3-s1 baseline

## Route

```text
/master/dev
```

## Purpose

The Dev Console landing page is Thor's private owner/developer entry point for future development tracking inside the Master System.

It is intended to eventually summarize:

- current version
- current phase and slice
- approval gates
- blockers and bugs
- evidence links
- child app progress
- deferred work
- AI/Lab proposal status

## Current Implementation

```text
apps/master-system/web/routes/master/dev/index.html
apps/master-system/route-contracts/dev-route.json
```

This slice updates the existing `/master/dev` shell into a Dev Console landing page shell.

## Scope

The Dev Console landing page is platform-level, not Roadside-only.

Roadside Market Manager is the first child app, but future child apps must remain independent.

## Private Boundary

```text
MY EYES ONLY
Thor owner/developer only
not public-facing
Thor-approved and owner-gated
```

## Safety Boundary

The Dev Console must not:

- silently change code
- approve itself
- bypass Thor approval gates
- push updates
- execute AI actions
- alter live systems

## Not Built Yet

- live roadmap tracking
- dynamic progress data
- blocker feeds
- evidence feeds
- child app dashboard connections
- code generation
- Master AI execution
- Lab AI execution
- runtime server behavior
- dangerous automation

## Next Slice

```text
v010-p3-s2 — Add focus/cycles/modules pages
```
