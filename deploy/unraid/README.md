# MSC on Unraid

Unraid is the first portable host for MSC, not a permanent hardware assumption. This profile keeps runtime state outside the repository, keeps internal services off host ports, and preserves `/msc` as the stable application entrypoint.

## Start on the LAN

```bash
cd deploy/unraid
cp .env.example .env
chmod +x bootstrap.sh backup.sh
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

Install/sign in to Tailscale on the Android phone and set the MSC app's **Server** field to the private HTTPS URL ending in `/msc`. The Android wrapper already accepts complete `http://` and `https://` server addresses.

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
