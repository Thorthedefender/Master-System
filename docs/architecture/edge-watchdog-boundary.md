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

## v011-p1-s2 Architecture Update

Edge watchdog work remains planned/static.

No monitoring runtime is built.

No alert runtime is built.

No outage detection runtime is built.

No Raspberry Pi watchdog runtime is built.

No service restart is built.

No self-healing is built.

Future watchdog work requires later Thor-approved slices.

## v011-p1-s4 Edge Node Documentation Update

Edge/watchdog work remains planned architecture only.

The Raspberry Pi 2 may be a future first-wave watchdog candidate named master-edge-node-01.

master-edge-node-01 is not the Master System.

master-edge-node-01 is not Master AI.

master-edge-node-01 is not Lab AI.

master-edge-node-01 is not the main database.

master-edge-node-01 is not production runtime.

The edge node may eventually watch whether the Master System is reachable and help alert Thor.

The edge node must not depend only on the Master System to detect Master System failure.

No monitoring runtime is built in this slice.

No alert runtime is built in this slice.

No Pi service is built in this slice.

No outage detection runtime is built in this slice.

No service restart is built in this slice.

No self-healing is built in this slice.
