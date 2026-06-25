# Edge Watchdog Boundary

Status: v010-p6-s1 baseline

Classification: MY EYES ONLY

## Purpose

Master System must not be the only system responsible for knowing when Master System is down.

An external edge/watchdog path is required long-term.

The first-wave edge concept includes a Raspberry Pi 2 class watchdog node, but this slice does not build watchdog runtime.

## Edge Node Role

The edge node may later help detect Master System availability, network reachability, and outage conditions.

The edge node is not the main AI computer.

The edge node is not the main database.

The edge node is not the production server.

The edge node is not the Lab AI runner.

## Boundary Rules

No edge watchdog checks are built in this slice.

No edge node polling is built in this slice.

No Pi watchdog polling is built in this slice.

No alerts are built in this slice.

No monitoring runtime is built in this slice.

No service restart is built in this slice.

No self-healing is built in this slice.

## v010-p6-s1 Boundary

This slice adds architecture documentation only.

No watchdog runtime is built in this slice.

No alert runtime is built in this slice.

No dangerous automation is built in this slice.
