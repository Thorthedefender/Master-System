# Edge Node Boundary

Status: baseline placeholder

# Edge Node Boundary

Status: v011-p1-s4 baseline

Classification: MY EYES ONLY

Audience: Thor owner/developer only

## Boundary

Edge node work is planned only.

An edge node is a support/watchdog node, not the Master System itself.

An edge node may later help observe availability, power/network state, and alert paths.

An edge node must not become a hidden control plane.

An edge node must not silently restart services without owner-approved rules.

An edge node must not silently change production.

An edge node must not silently change local models.

## Current Candidate

```text
master-edge-node-01
```

Candidate hardware:

```text
Raspberry Pi 2
```

Current role:

```text
planned first-wave watchdog candidate only
```

## Not Built

No edge watchdog runtime is built.

No monitoring runtime is built.

No alert runtime is built.

No outage detection runtime is built.

No Pi service is built.

No service restart is built.

No self-healing is built.

No dangerous automation is built.
