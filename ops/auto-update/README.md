# MSC runtime update system

MSC uses two delivery paths for the same CI-approved runtime commit:

1. **Push path** — after `main` passes `Ingest Node Tests`, GitHub Actions advances `deploy-approved` and can invoke the Windows self-hosted `msc-deploy` runner.
2. **Pull safety net** — a Windows scheduled task periodically fetches `deploy-approved`; if the local deployment is behind, it invokes the exact same deployment engine.

The pull path exists specifically for cases where the push runner was offline, Windows was rebooting, the workflow could not reach the runner, or another temporary problem caused a tested update to be missed.

## Approval model

`main` is the source branch, but **`main` itself is not the deployment approval signal**.

A successful `Ingest Node Tests` run advances the repository branch/reference:

```text
deploy-approved
```

Both push and pull deployment paths accept only that approved SHA. This prevents the pull checker from racing ahead to an untested `main` commit.

## Shared deployment engine

Both delivery paths call:

```text
ops/auto-update/deploy-main.ps1
```

That engine:

- refuses dirty deployment checkouts;
- fetches `main` and `deploy-approved`;
- verifies the requested target equals `deploy-approved`;
- verifies the target is contained in `main`;
- validates Docker Compose before deployment;
- preserves Docker named volumes;
- rebuilds/starts MSC;
- requires the configured HTTP health check to become healthy;
- records the deployed SHA;
- resets to the previous SHA and rebuilds it if deployment/health validation fails.

Connector repair remains a separate task. The updater does not add connector-specific probing or mutations.

## One-time push setup

Install one GitHub self-hosted runner on the MSC Windows machine and give it the custom label:

```text
msc-deploy
```

Recommended repository variables:

| Variable | Recommended value |
| --- | --- |
| `MSC_AUTO_DEPLOY_ENABLED` | `true` after the runner is tested |
| `MSC_DEPLOY_ROOT` | `C:\Users\joe70\MSC` |
| `MSC_DEPLOY_COMPOSE_FILE` | `C:\Users\joe70\MSC\docker\compose\msc.integrated.yml` once synchronized into `main` |
| `MSC_DEPLOY_PROJECT` | `msc` |
| `MSC_DEPLOY_HEALTH_URL` | `http://127.0.0.1:8010/api/health` |

Keep `MSC_AUTO_DEPLOY_ENABLED` unset/false until the self-hosted runner and live compose path are confirmed.

## One-time pull-safety-net setup

After the current MSC tree is synchronized on the Windows machine, install the scheduled checker from PowerShell:

```powershell
cd C:\Users\joe70\MSC
.\ops\auto-update\install-pull-checker.ps1
```

Default behavior:

- check at Windows logon;
- check every 15 minutes;
- fetch `origin/main` and `origin/deploy-approved`;
- do nothing when already current;
- refuse a diverged or dirty checkout;
- invoke the shared safe deployment engine only when the local SHA is behind the CI-approved SHA.

The installer publishes telemetry under:

```text
C:\Users\joe70\MSC\runtime\update-state
```

The repository Compose model mounts that directory read-only into Master at `/update-state`, allowing `/master/updates` and `/api/update/status` to show updater state without giving the web UI permission to execute host commands.

## Update flow

```text
merge to main
    |
    v
Ingest Node Tests
    |
    +-- fail --> deploy-approved does not move
    |
    v
advance deploy-approved to tested SHA
    |
    +--------------------------+
    |                          |
    v                          v
PUSH PATH                  PULL SAFETY NET
self-hosted runner         scheduled Windows checker
    |                          |
    +-------------+------------+
                  |
                  v
         deploy-main.ps1
                  |
                  v
        compose validate/build
                  |
                  v
            HTTP health gate
                  |
        +---------+---------+
        |                   |
     healthy             unhealthy
        |                   |
 record SHA       restore previous SHA
```

## Desktop and Android clients

Most visible MSC changes are server/UI changes. Both the Windows and Android apps are thin shells around the live MSC Control Center, so those changes appear after the runtime updates without replacing the native client.

Native client binaries are a separate lane:

- Windows EXE replacement will use a prompted native updater rather than silently replacing the running process.
- Android APK replacement will use an Android-supported prompted install/update flow.
- Clients should ask MSC's Update Center for version information instead of embedding private GitHub credentials.

The current update manifest is `config/msc-update-manifest.json`.
