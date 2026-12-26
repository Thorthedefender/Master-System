# MSC on Unraid

Unraid is the current portable MSC host, not a permanent hardware assumption. Runtime state lives outside the repository, internal services remain Docker-private, and **Secure Connector is the only normal LAN trust boundary**.

## Current topology

```text
Windows / Android / LAN browser
            |
            v
Unraid:8010 -> Secure Connector:8443
                     |
                     v
              Master:8000
                     |
        +------------+------------+
        |                         |
        v                         v
 ingest-node:8085       receipt-sandbox:8090
 Docker-private          Docker-private

optional direct remote (owner-selected, no VPN):
Caddy HTTPS -> Secure Connector:8443 -> Master
```

Master does **not** publish a normal host port. Ingest and receipt services are private. Public exposure remains opt-in.

## Fresh install

```bash
cd deploy/unraid
cp .env.example .env
# edit .env for host paths / LAN URL
chmod +x *.sh
./bootstrap.sh
./readiness.sh
```

Defaults:

```text
MSC_DATA_ROOT=/mnt/user/appdata/msc
MSC_DROP_ROOT=/mnt/user/msc/drop
MSC_MIGRATION_SOURCE_ROOT=/mnt/user/appdata/msc/migration-sources
```

The normal LAN entrypoint is:

```text
http://<UNRAID-LAN-IP>:8010/msc
```

Do not create a router port-forward for 8010.

## Device trust

Secure Connector uses device-bound asymmetric identity.

Owner flow:

```bash
./connector-admin.sh issue owner_admin "Owner Windows"
./connector-admin.sh list
./connector-admin.sh approve DEVICE_ID owner_admin
```

Mobile owner devices normally use `owner_mobile`.

Private keys stay on the enrolled device. Connector stores public-key identity/fingerprint data and issues authenticated sessions after challenge/response verification.

## Readiness

Run:

```bash
./readiness.sh
```

Readiness verifies:

- Docker and Compose v2;
- local Connector internal token;
- persistent directories and expected runtime UIDs;
- ingest drop and migration-source directories;
- Compose validity;
- Master health;
- Secure Connector health;
- LAN port ownership;
- active owner-admin enrollment.

A clean owner deployment should finish with zero failures.

## Migration source area

Legacy or pre-existing owner exports can be copied into:

```text
MSC_MIGRATION_SOURCE_ROOT
```

Master sees that directory as read-only `/migration-sources`.

Optional owner-controlled discovery concurrency is configured in the host-local `.env`: `MSC_MIGRATION_DISCOVERY_WORKERS=1` (default), `auto`, or a positive integer. `MSC_MIGRATION_RESOURCE_POLICY` is blank by default; setting its JSON value enables normal/high-power worker limits and RAM reserves during owner-selected local-time windows. Both values are passed to Master by Compose. Recreate Master through the normal deployment procedure to apply changes. See `docs/migrations/source-audit/PR33-TXN-315-RESOURCE-POLICY.md` for the policy fields. This controls read-only discovery only; it does not start migrations, enforce exclusive host reservations, or enable GPU execution.

For the Learning Thor full-ingest corpus, use the hash-verified staging helper instead of an ad-hoc copy:

```bash
./learning-thor-corpus-preflight.sh /path/to/MSC_Learning_Thor_Full_Ingest_2026-09-23.zip
./learning-thor-migration-source.sh /path/to/MSC_Learning_Thor_Full_Ingest_2026-09-23.zip
```

The first command performs the private-corpus parser/migration regression read-only. The second performs an atomic SHA-256-verified copy into `MSC_MIGRATION_SOURCE_ROOT`; it refuses to overwrite different bytes and does not start the migration. After staging, use **Master → Migrations → Discover sources** to preview, hash-lock, approve, and explicitly start the Learning Thor plan.

The Migration Center can inventory supported JSON / SQLite / ZIP / text sources without importing them. Unknown schemas require explicit mapping into a normalized migration preview before an owner can create, approve, and apply a migration plan.

The migration directory is **not** the same thing as the normal ingest drop. Use the migration path for old structured state that needs deliberate mapping; use the ingest drop for the later bulk knowledge/media ingest pipeline.

## Massive ingest

For large watched-drop imports, Unraid defaults to:

```text
MSC_INGEST_AUTO_SCAN=false
```

Copy the prepared ingest file into `MSC_DROP_ROOT`, open **Ingest → Preflight drop**, and review archive/member/storage limits before starting anything. Preflight performs no staging or database writes.

After the report is ready, start the source from the Ingest UI. Large scans run asynchronously inside the ingest node, so a browser/proxy request does not need to remain open while hashing and staging continue.

The default per-file/archive limits are host-local settings in `.env`; change a limit only after the preflight report shows what the real source needs.

See `docs/ingest/massive-ingest.md` for the full workflow.

### Round-scoped clean ingest reset

During the current development round, if ingest state is known-bad, preview the
controlled reset rather than manually deleting database rows or staging files:

```bash
./ingest-reset.sh
```

The destructive path requires the explicit confirmation token:

```bash
./ingest-reset.sh --apply --confirm RESET-INGEST
```

The reset preserves `MSC_DROP_ROOT`, backs up the ingest/Learning/receipt
SQLite state plus file inventories, wipes ingest-owned runtime state, removes
only Learning Fabric records derived from `ingest_artifact` sources, clears
the non-authoritative receipt sandbox, restarts the affected services, and
checks health. Human Identity, Memory, World, Medical, Generator, Connector and
other authoritative stores are not part of this reset.

See `docs/ingest/round-clean-reset.md` for the exact boundary and acceptance
sequence.

After the clean Learning Thor re-ingest completes, verify the whole path with:

```bash
./ingest-acceptance.sh
```

That check is read-only and fails unless ingest approval, delivery receipts and
Learning provenance all reconcile for the latest Learning Thor job.

## Backup

Run:

```bash
./backup.sh
```

For the later Learning Thor bulk move, the watched-drop lane is intentionally
configured with much larger local-file/archive ceilings than browser upload.
Current Unraid defaults are 8 GiB per artifact, 50,000 archive members, and
128 GiB total unpacked content. Those are still hard ceilings, not targets:
preflight also requires enough free space plus a 10% safety margin before
staging begins.

Password-protected ZIPs (including WinZip AES) can be unlocked from Ingest
Control Center with a per-source temporary passphrase. The passphrase exists
only in ingest-process memory, expires automatically, and is cleared after
processing. The original encrypted archive is preserved while decrypted
artifact bytes enter protected ingest staging.

The backup script:

1. records whether optional remote/public edge profiles are running;
2. stops the stack briefly for a consistent SQLite/WAL snapshot;
3. archives `MSC_DATA_ROOT`;
4. writes a SHA-256 checksum;
5. restores the full core stack and any optional profiles that were running.

Default backup root:

```text
/mnt/user/backups/msc
```

## Auto-updater

MSC uses a CI-approved ref:

```text
main -> tests -> deploy-approved
```

The Unraid pull lane is:

```bash
./update-check.sh
```

The shared deployment engine:

- refuses a dirty deployment checkout;
- requires current Master + Connector health before update;
- records active enrolled device IDs/fingerprints/roles;
- creates a consistent pre-update backup by default;
- accepts only the current `deploy-approved` SHA contained in `main`;
- validates Compose;
- rebuilds the stack without deleting external state;
- requires post-deploy Master + Connector health;
- runs Unraid readiness;
- verifies previously active enrolled devices survived unchanged;
- records continuity evidence;
- resolves isolated prebuilt images by ID instead of inspecting running live containers;
- tests candidate and prior Master startup on a private SQLite backup of the live relational store before switching images (healthy-stack updates);
- pins exact prior core image IDs and verifies the actual running image IDs after deployment or rollback;
- restores the previous checkout and pinned images when deployment/readiness/continuity fails, then requires health, readiness and enrollment continuity before reporting rollback success.

A successful image rollback does **not** prove compatibility of every older database write path. Do not automatically restore all appdata or claim data rollback: later writes could be lost. Keep the verified pre-update archive and the failed-state diagnostics. If rollback is unhealthy, stop automated retries, preserve both states, and obtain owner approval for any targeted database recovery. The checkout SHA and prior running image IDs are recorded separately in `update-state/pre-update-images.txt`. The relational probe only tests a copy of that database, not every live store; unhealthy recovery cannot perform the prior running-stack probe. Pinned rollback and staged image tags consume disk until explicitly retired after verified deployment.

The updater does **not** enroll, approve, revoke, or repair devices.

### Package installs and Git metadata

GitHub package archives intentionally do not contain `.git`.

A package install can be converted into an updater-capable deployment checkout with:

```bash
./updater-bootstrap.sh
```

The private repository must already be readable through a credential helper, SSH deploy key, or equivalent. The bootstrap script does not store a credential.

It verifies the package against the exact installed source SHA before creating Git metadata and refuses conversion if tracked package contents do not match that baseline.

Host-local `deploy/unraid/.env` and `runtime/` are ignored by Git.

## Direct remote access (LTE, 5G, external Wi-Fi) — no VPN

The owner-selected remote path is direct HTTPS: phone → public DNS address →
home router → self-hosted Caddy → MSC Secure Connector → Master. No overlay,
relay, VPN application or third-party tunnel is required. Only Caddy is public;
the existing LAN route and device enrollment are unchanged. The public edge
is explicitly opt-in and still requires MSC device-key authentication.

1. Enroll and approve the phone on the LAN first. Obtain a publicly routable
   home IP from your ISP and a DNS hostname you control (use DNS-only A/AAAA
   records; dynamic DNS can update a changing public IP). Carrier-grade NAT
   or ISP-blocked inbound ports cannot be repaired by MSC; request public IP
   service, or a working public IPv6 path with the correct firewall rules.
2. Edit the existing host-local .env without replacing tokens or appdata:
   `MSC_REMOTE_ACCESS_MODE=direct-https`, `MSC_REMOTE_PUBLIC=true`,
   `MSC_PUBLIC_HOSTNAME=<your real hostname>`,
   `MSC_REMOTE_HOSTNAME=<same hostname>`,
   `MSC_REMOTE_ACCESS_URL=https://<same hostname>/msc`,
   `MSC_CONNECTOR_ALLOW_REMOTE_ENROLLMENT=false`.
3. Forward external TCP 80 and 443 to Caddy's published host ports on Tower.
   If Unraid already owns host ports 80/443, set MSC_PUBLIC_HTTP_PORT=18080
   and MSC_PUBLIC_HTTPS_PORT=18443 and forward WAN TCP 80 to Tower:18080,
   WAN TCP 443 to Tower:18443. UDP 443 is optional. Do not forward the
   Unraid administration UI, LAN 8010, Master 8000, Connector 8443, ingest
   8085 or sandbox 8090. Do not enable UPnP or DMZ.
4. After the approved code is deployed and LAN health is confirmed, run
   `bash remote-enable.sh` from deploy/unraid. This starts only Caddy,
   checks the running Connector and compares its edge token without printing
   it, then verifies a publicly trusted TLS certificate for the configured
   hostname and unauthenticated denial boundaries. A failed new activation
   stops only Caddy; existing certificate data and LAN remain intact.
   `bash bootstrap.sh --remote` (or --public-edge) is the fresh-install path.
5. Set the enrolled MSC Android app's Server address to the printed HTTPS
   URL, disable Wi-Fi and verify connection with mobile data and no VPN.
   The local check intentionally bypasses router hairpin NAT; it is not WAN
   or cellular acceptance. If DNS uses IPv6, ensure that address actually
   reaches the edge, or omit the incorrect AAAA record. On LAN, a router
   with hairpin NAT or split DNS can make the same hostname usable; otherwise
   keep the existing LAN address.

Run `bash remote-check.sh` for a local recheck. To disable direct access,
stop only msc-public-edge using the public-edge Compose profile, remove the
router forwarding, and set MSC_REMOTE_PUBLIC=false in the host-local .env.
Master configuration-only status may not refresh until its next approved restart.
Never use a certificate bypass or public HTTP for authenticated MSC traffic.

## Legacy optional private overlay (not used for direct access)

This compatibility profile is not required or enabled by the direct path.
The optional remote profile runs Tailscale Serve with HTTPS, a private
Caddy gateway and the same Secure Connector device-key authentication used
on the LAN. Tailnet membership is not MSC enrollment.

1. Enroll and approve the phone/desktop on the LAN first. Enable MagicDNS
   and HTTPS certificates in your Tailscale admin console. Restrict tailnet
   grants to your authorized devices/users and TCP 443 on the MSC node.
2. Edit the existing host-local .env (do not replace it):
   MSC_REMOTE_ACCESS_MODE=tailscale, MSC_REMOTE_PUBLIC=false,
   MSC_TAILSCALE_HOSTNAME=msc-control, MSC_CONNECTOR_ALLOW_REMOTE_ENROLLMENT=false.
   Supply a host-local first-join TS_AUTHKEY if the node has no persisted
   state. Do not paste keys into chat, logs or Git.
3. After the approved upgrade is deployed and the LAN stack is healthy, run
   `bash private-remote-enable.sh`. This starts only the two optional remote containers,
   verifies the running Connector supports the private boundary, and retries
   local readiness checks. A failed first activation stops only that optional
   pair and preserves persisted state. The diagnostic binds the Serve route
   to the node’s actual tailnet DNS name and prints the URL only after all
   local checks pass. For a fresh MSC install use
   `bash bootstrap.sh --private-overlay` instead, then `bash private-remote-check.sh`.
   If the node is not authorized or Serve is unavailable, complete tailnet
   setup before proceeding. Set MSC_REMOTE_ACCESS_URL to the reported
   HTTPS address ending in /msc, and recreate Master to refresh its
   configuration-only status.
4. Install/activate Tailscale on your already MSC-enrolled phone, join the
   same authorized tailnet, and set the MSC app server URL to that HTTPS URL.
   Turn Wi-Fi off, use cellular data and verify MSC key authentication,
   page loading and permitted operations. The existing LAN URL remains valid.
   No automatic fallback to an insecure or alternate server is added.

The private gateway shares the Tailscale container network namespace and listens only on loopback. Docker DNS remains enabled for Connector discovery; custom TS_EXTRA_ARGS are not passed to this private profile. No host port is published by either service.
No Funnel, exit node or subnet router is configured. Do not forward 8010,
8000, 8443, 8085 or 8090 from the internet. Tailscale coordination and
relay connectivity are external dependencies; a working LAN is not proof
of remote connectivity. The local diagnostic does not prove cellular reachability. A successful
activation does not recreate Master, so its configuration-only remote status
may remain unchanged until its next approved restart. The actual HTTPS URL
printed by the diagnostic is the client configuration value.
To disable the private route, run
`docker compose --profile remote stop msc-remote-access msc-private-edge`
from this directory. Keep persistent node state for later use.
If upgrading an already-enabled older remote profile, make sure the configured Caddy image is available locally before the updater runs (it uses --pull never); otherwise use the normal manual bootstrap after the approved update. The public edge is separate; if previously running, explicitly stop it
before relying on private-only access and remove its router forwarding.

## Public HTTPS edge

Public Caddy exposure is intentionally separate and opt-in. Caddy and Secure
Connector authenticate each other with a dedicated host-local edge token that
bootstrap generates separately from the Connector internal-admin token. The
Connector ignores forwarded client-address metadata unless that edge token is
valid.

For direct remote activation of an already deployed stack, run:

```bash
bash remote-enable.sh
```

The script refuses that path unless public exposure was explicitly enabled and a real hostname was configured. Secure Connector remains between Caddy and Master.

## Generation providers

Writing/video providers are optional. Blank provider URLs mean disabled.

Provider credentials stay in the host-local `.env`. MSC exposes provider configuration status but never returns provider tokens.

Generation jobs do not run automatically; an owner must explicitly execute a job through a configured provider.

## State portability

To move MSC to later hardware:

1. copy/clone the source checkout;
2. restore/copy the external `MSC_DATA_ROOT`;
3. carry the host-local `.env` values appropriate to the new host;
4. start the stack;
5. run `readiness.sh`;
6. verify enrolled device continuity.

The application entrypoint remains `/msc`.

## Security invariants

- Secure Connector is the normal LAN/remote trust boundary.
- Master is not directly host-published.
- Ingest and receipt services remain Docker-private.
- No Docker socket is mounted into Master.
- Service databases are not cross-mounted into other services.
- Migration sources are read-only inside Master.
- Medical data is person-scoped and private by default.
- Learning/model output is candidate evidence until reviewed.
- Generation provider execution is explicit, not automatic.
- Public exposure remains opt-in.
- Host update execution remains outside the web runtime.
