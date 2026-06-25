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
