# MSC on Unraid

Unraid is the first portable host for MSC, not a permanent hardware assumption. This profile keeps runtime state outside the repository, keeps internal services off host ports, and preserves `/msc` as the stable application entrypoint.

## Start on the LAN

```bash
cd deploy/unraid
cp .env.example .env
chmod +x bootstrap.sh backup.sh update-check.sh
./bootstrap.sh
```

Edit `.env` before startup. The default persistent state root is `/mnt/user/appdata/msc` and the default ingest drop is `/mnt/user/msc/drop`.

The LAN entrypoint is:

```text
http://<UNRAID-LAN-IP>:8010/msc
```

Do not create a router port-forward for port 8010.

## Private off-network phone access

The optional `remote` Compose profile runs a Tailscale edge container. Tailscale Serve terminates HTTPS inside the private tailnet and proxies only to the Master runtime. Funnel is disabled in `tailscale/serve.json`, so this profile is not a public internet endpoint.

Configure the Tailscale variables in `.env`, enroll the container in the same tailnet as the phone, then run:

```bash
./bootstrap.sh --remote
```

Install/sign in to Tailscale on the Android phone and set the MSC app's **Server** field to the private HTTPS URL ending in `/msc`. The Android wrapper already accepts complete `http://` and `https://` server addresses. Once the private hostname is saved, the same URL can be used whether the phone is on the home LAN or away from it, as long as the phone is connected to the tailnet.

Useful Tailscale references:

- https://tailscale.com/docs/features/containers/docker
- https://tailscale.com/docs/features/containers/docker/docker-params
- https://tailscale.com/docs/features/tailscale-serve
- https://tailscale.com/docs/features/magicdns

## Network boundary

```text
LAN client ----> Unraid:8010 --------------------+
                                                 |
Remote phone -- private Tailscale HTTPS edge ----+
                                                 |
                                                 v
                                        master-system:8000
                                                 |
                                  +--------------+--------------+
                                  v                             v
                          ingest-node:8085             receipt-sandbox:8090
                          Docker-private                Docker-private
```

Only Master publishes a LAN port. Ingest and receipt services remain Docker-private. The remote edge joins only the edge network. The parked node connector is not exposed or probed.

## Push + pull update redundancy

The Unraid host gets the same two-lane update design as the Windows host:

```text
CI-approved main
      |
      +--> GitHub self-hosted Linux runner --> deploy-main.sh
      |
      +--> scheduled update-check.sh --------> check-main.sh --> deploy-main.sh
```

Both paths ultimately use `ops/auto-update/deploy-main.sh`, so compose validation, the `deploy-approved` gate, health checks, dirty-checkout refusal, and rollback behavior are shared.

For the push lane, install a GitHub Actions self-hosted runner on the deployment host (or a tightly scoped management VM with access to that deployment checkout), give it the custom label `msc-unraid-deploy`, configure the `MSC_UNRAID_*` repository variables used by `.github/workflows/msc-main-auto-update.yml`, and only then set `MSC_UNRAID_AUTO_DEPLOY_ENABLED=true`.

For the pull safety net, schedule this host-side wrapper periodically:

```bash
/path/to/Master-System/deploy/unraid/update-check.sh
```

A 15-minute schedule is a reasonable default. On Unraid, this command can be placed in your preferred persistent host scheduler / User Scripts setup. Keep it host-side; do not mount the Docker socket into the Master cognitive runtime just to let the application update itself.

The persistent deployment checkout must stay clean and must have its own read access to the private repository. GitHub runner credentials in a temporary Actions checkout do not automatically authorize a separate long-lived deployment checkout.

## Portable state and backup

Run:

```bash
./backup.sh
```

The backup script briefly stops the stack so SQLite/WAL and remote-edge state are captured consistently, archives `MSC_DATA_ROOT`, writes a SHA-256 checksum, then restores the services that were running.

To move MSC to later rack hardware, copy the repository/deployment checkout and the external state tree, change only host-specific `.env` values, bring the Compose stack up, and validate `/api/health` plus `/msc`. The application route does not change with the hardware.

## Security invariants

- no router port-forward is required;
- no public Funnel endpoint;
- no remote-access credential is stored in Git, the APK, or the EXE;
- no Docker socket is mounted into Master;
- internal service databases are not mounted into Master;
- connector remains parked;
- remote access does not relax owner approval or execution boundaries.
