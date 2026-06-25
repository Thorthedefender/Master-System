# Market Manager Platform — Naming and Hierarchy Rules

Status: Active architecture rule  
Applies to: Master System v0.1.0 and all future Market Manager Platform work  
Slice: v010-p0-s1 — Confirm Market Manager Platform naming rules

## Purpose

This document locks the naming and hierarchy rules for the Market Manager Platform before Master System development proceeds.

The Master System must be built as a platform-level owner/developer command system. It must not be described or implemented as Roadside-only.

## Correct Hierarchy

```text
Market Manager Platform
│
├── Master System
│   ├── Master Console
│   ├── Dev Console / Dev Dashboard
│   ├── Master AI
│   └── Lab AI
│
└── Apps
    ├── Roadside Market Manager
    ├── Future Vendor Portal
    ├── Future Supplier Portal
    ├── Future Customer App
    └── Future platform apps
```

## Locked Naming Rules

1. Market Manager Platform is the full platform family.
2. Roadside Market Manager is the first app inside the family.
3. Master System is platform-level, not Roadside-only.
4. Master System is Thor’s private owner/developer command system for the entire Market Manager Platform.
5. Future apps must start at their own version baselines.
6. Future apps must not inherit Roadside Market Manager’s version number.
7. Master System must not be described as customer-facing, vendor-facing, supplier-facing, employee-facing, client-facing, or public-facing.

## Correct Wording

Use this wording when describing the Master System:

```text
The Master System is Thor’s private owner/developer command system for the entire Market Manager Platform.

Roadside Market Manager is the first app controlled by it.
```

## Forbidden / Incorrect Wording

Avoid wording that implies:

- Wording that incorrectly limits the Master System to only Roadside Market Manager.
- Roadside Market Manager is the whole platform.
- Future apps inherit Roadside Market Manager version numbers.
- Master System is public-facing.
- Master System is for customers, vendors, suppliers, employees, clients, or outside users.

## Platform vs App Rule

```text
Platform = Market Manager Platform
Owner/developer command system = Master System
First child app = Roadside Market Manager
Future child apps = independent version baselines
```

## Acceptance for v010-p0-s1

This slice is acceptable when:

- This document exists.
- README.md uses Market Manager Platform naming.
- full-roadmap.md uses Market Manager Platform naming.
- full-roadmap.json uses Market Manager Platform naming.
- Roadside Market Manager is identified as the first app, not the full platform.
- Master System is identified as platform-level, not Roadside-only.
- Future app version independence is documented.
- No build action is started beyond this naming-rule confirmation slice.
