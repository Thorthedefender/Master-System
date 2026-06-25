# Private Owner/Developer Access Boundary

Status: v010-p1-s5 baseline

## Classification

```text
MY EYES ONLY
```

The Master System is Thor's private owner/developer command system for the Market Manager Platform.

## Audience

```text
Thor owner/developer only
```

## Not Public-Facing

The Master System is not public-facing.

It is not for:

- customers
- vendors
- suppliers
- employees
- clients
- outside users
- general operators

## Applies To Current Routes

```text
/master
/master/dashboard
/master/control
/master/dev
```

## Required Language

Master System route shells and route contracts should clearly state:

- MY EYES ONLY
- Thor owner/developer only
- not public-facing
- not for customers, vendors, suppliers, employees, clients, outside users, or general operators
- Thor-approved and owner-gated

## Owner Gate Rule

Access, review, control, AI actions, and future automation must remain Thor-approved and owner-gated.

## Scope Rule

The Master System remains platform-level, not Roadside-only.

Roadside Market Manager is the first child app controlled by the Master System.

Future apps must keep independent version baselines.

## Runtime Boundary

This slice does not build:

- authentication runtime
- authorization runtime
- public roles
- invite flows
- customer/vendor/supplier portals
- employee/operator access
- runtime server behavior
- dangerous automation

## Next Slice

```text
v010-p1-s6 — v0.1 Phase 1 approval lock
```
