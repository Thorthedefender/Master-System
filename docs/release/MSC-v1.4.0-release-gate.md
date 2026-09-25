# MSC v1.4.0 release gate

This document is the owner-controlled gate between the completed development
round and the first real update of the existing v1.3.0 Tower installation.

**Nothing in this checklist authorizes an automatic merge, production deploy,
public exposure, profile grant, or bulk ingest. Each remains an explicit owner
action.**

## Automated release-candidate gates

The same final source SHA must pass all of these before Tower is touched:

- Ingest Node Tests
- Build Windows Control Center v1.4.0
- Build Android Control Center v1.4.0
- Package Unraid v1.4.0
- release-candidate consistency contract
- Docker Compose validation and image builds
- Caddy direct-HTTPS configuration validation
- canonical route/navigation regression tests
- Secure Connector enrollment/auth/session/proxy tests
- person-bound Identity authorization tests
- mass-ingest preflight, encrypted ZIP, resume, source-stability and stress tests

## v1.3.0 -> v1.4.0 Tower update gate

Known pre-update runtime baseline:

- main baseline: `e14d88283a265d6ea56f9135358dacedb17404d3`
- deployed runtime: v1.3.0
- existing Connector database and enrolled devices are production state
- application/runtime data lives outside the source checkout

Before applying v1.4.0:

1. Run current v1.3.0 readiness and record the result.
2. Confirm the Windows owner device and Android owner device are active.
3. If the package install has no Git metadata, use the reviewed
   `updater-bootstrap.sh` only after the private repository is readable with
   owner-configured read-only Git credentials. For a legacy package that does
   not yet contain that script, the bootstrap may be placed outside the runtime
   (for example under `/tmp`) and run with
   `--root /mnt/plex/plex1/MSC`. The bootstrap script itself is therefore not
   copied into or treated as part of the v1.3 runtime being verified.
4. Run the updater through the CI-approved `deploy-approved` ref, not a manual
   file replacement.
5. Require the updater's pre-update consistent state backup.
6. Require Master + Secure Connector health after deployment.
7. Require full Unraid readiness after deployment.
8. Require enrolled-device continuity for device ID, public-key fingerprint,
   role, and Human Identity person binding.
9. Verify Windows and Android can authenticate using their existing private
   device keys.
10. For the first live update, run the deploy engine with the explicit
    `--exercise-rollback` flag. It first requires the approved v1.4 target to
    pass health/readiness/device-continuity, then deliberately restores the
    previous code SHA, validates that runtime, and leaves v1.3 active.
11. Run the normal updater again (without `--exercise-rollback`) to advance to
    v1.4.0 and repeat readiness.

Any failed gate stops the update. Do not work around a failed continuity or
readiness check by deleting state or re-enrolling devices.

## Human Identity gate before Learning Thor ingest

Before bulk Learning Thor material is promoted into person-scoped context:

- create/bind the owner's Human Identity profile to the owner's enrolled device;
- represent dependents that are legitimately guardian-managed as
  `guardian_managed`;
- grant parent/guardian rights explicitly rather than deriving them from an
  owner-admin device role;
- keep independent adults `self_controlled`;
- allow third parties to contribute observations/inferences without converting
  those claims into first-person evidence;
- require the profile subject or explicitly granted authority to
  confirm/correct/reject self-controlled profile assertions.

Device trust answers *which enrolled device is present*. Human Identity and
relationship grants answer *which person is acting and what that person may
change*.

## Direct off-network HTTPS gate

The current off-network design does not require Tailscale or WireGuard.

```text
Internet
  -> HTTPS :443
  -> Caddy
  -> authenticated Caddy-to-Connector edge token
  -> Secure Connector
  -> ECDSA P-256 enrolled-device possession proof
  -> device-bound Human Identity person
  -> private Master runtime
```

Public HTTPS stays disabled until the owner explicitly enables it.

Before enabling it:

- configure a real DNS hostname;
- confirm certificate issuance/reachability requirements;
- keep Master, ingest, databases, Docker and Connector internal APIs private;
- keep remote new-device enrollment disabled;
- confirm the dedicated edge token was generated locally;
- run `readiness.sh --public`;
- verify a forged edge marker is rejected;
- verify an already-enrolled device can authenticate remotely;
- verify the browser session cookie is Secure/HttpOnly/SameSite=Strict;
- verify public-edge authentication rate limiting is active.

## Learning Thor mass-ingest gate

Use the Tower/LAN watched-drop path for the first massive dataset instead of
trying to push the entire corpus through a browser upload.

Current guarded watched-drop defaults:

- 8 GiB maximum per artifact;
- 50,000 archive members;
- 128 GiB total unpacked archive content;
- 10% free-space safety margin;
- watched-drop auto-scan off by default.

The ingest pipeline must preflight before the owner starts the scan. It rejects
unsafe paths, over-limit archives, insufficient storage, and sources that change
while they are being processed.

Password-protected ZIP/WinZip AES sources use a per-source temporary passphrase.
The passphrase exists only in ingest-process memory, expires automatically, and
is removed after processing. The original encrypted source is preserved; the
passphrase is not written into SQLite, manifests, audit events, or job metadata.

Interrupted jobs resume by source hash and verify/reuse already staged artifacts
rather than silently duplicating them.

## Completion definition

This round is complete only after:

1. one exact final SHA has all automated release-candidate workflows green;
2. the owner explicitly approves promotion;
3. the real Tower v1.3.0 -> v1.4.0 update and rollback test passes;
4. existing device trust and persistent state survive;
5. person/profile bindings are verified;
6. the owner explicitly chooses whether to enable public HTTPS;
7. a small representative ingest succeeds before the massive Learning Thor
   ingest is started.
