# Master System Architecture Overview

Status: v010-p6-s1 baseline

Classification: MY EYES ONLY

Audience: Thor owner/developer only

## Purpose

Master System is Thor's private owner/developer command system for the Market Manager Platform.

Master System is platform-level, not Roadside-only.

It is not public-facing.

It is not for customers, vendors, suppliers, employees, clients, outside users, or normal operators.

## Platform Hierarchy

```text
Market Manager Platform
  Master System
    Master Console
    Dev Console
    Master AI
    Lab AI
    Edge Watchdog boundaries
  Apps
    Roadside Market Manager
    future apps
```

## Core Principle

Master System exists to let Thor own, understand, control, inspect, and govern the platform.

The design is self-hosted-first, local-backup, and cloud-host-future.

## v010-p6-s1 Boundary

This slice adds architecture documentation only.

No runtime server is built in this slice.

No API listener is built in this slice.

No database is built in this slice.

No auth runtime is built in this slice.

No live control actions are built in this slice.

No monitoring runtime is built in this slice.

No alerts are built in this slice.

No AI execution is built in this slice.

No dangerous automation is built in this slice.

## v011-p1-s2 Architecture Update

Master System remains Thor's private owner/developer-only command system for the Market Manager Platform.

Master System remains platform-level, not Roadside-only.

Market Manager Platform remains the overall platform/family name.

Roadside Market Manager remains the first app inside the Market Manager Platform family and is not the whole platform.

This update is documentation-only.

No runtime server, API listener, database, auth runtime, monitoring runtime, alert runtime, AI execution, Master AI execution, Lab AI execution, model calls, prompt execution, memory writes, local model updates, edge watchdog runtime, service restart, self-healing, release action, deployment, or dangerous automation is built by this update.
