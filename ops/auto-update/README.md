# MSC update system

MSC uses two delivery paths for the same CI-approved runtime commit:

1. **Push path** — after `main` passes `Ingest Node Tests`, GitHub Actions advances `deploy-approved` and can invoke the Windows self-hosted `msc-deploy` runner.
2. **Pull safety net** — a Windows scheduled task periodically fetches `deploy-approved`; if the local deployment is behind, it invokes the exact same deployment engine.

The pull path exists specifically for cases where the push runner was offline, Windows was rebooting, the workflow could not reach the runner, or another temporary problem caused a tested update to be missed.

## Approval model

`main` is the source branch, but **`main` itself is not the deployment approval signal**.

Every push to `main` runs the integrated `Ingest Node Tests` workflow. A successful run advances:

```text
deploy-approved
```

Both push and pull deployment paths accept only that approved SHA. This prevents the pull checker from racing ahead to a newer untested `main` commit.

## Shared runtime deployment engine

Both delivery paths call:

```text
ops/auto-update/deploy-main.ps1
```

That engine:

- refuses dirty deployment checkouts;
- verifies the currently running Master and Secure Connector are healthy before touching code;
- captures a pre-update snapshot of active enrolled Connector devices;
- creates a consistent pre-update state backup by default;
- fetches `main` and `deploy-approved`;
- verifies the requested target equals `deploy-approved`;
- verifies the target is contained in `main`;
- validates Docker Compose before deployment;
- preserves external runtime state;
- rebuilds/starts MSC;
- requires Master + Connector health and the Unraid readiness gate after deployment;
- verifies every previously active enrolled device still exists with the same device ID, fingerprint, role, and Human Identity person binding;
- records the deployed SHA and continuity evidence;
- resets to the previous SHA and rebuilds it if deployment, readiness, or enrollment-continuity validation fails.

The updater still does **not** enroll, approve, revoke, or otherwise repair Connector devices. It only verifies that the trust state survived the update.

For the first live Tower upgrade, `deploy-main.sh --exercise-rollback` is an
explicit test mode. It deploys the current CI-approved target, requires all
normal health/readiness/continuity gates, then deliberately restores the
previous code SHA and validates it. A successful exercise leaves the previous
runtime active so the owner can perform the normal update once more.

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
| `MSC_STAGE_CLIENT_UPDATES` | `true` after the same runner is ready to receive verified EXE/APK builds |
| `MSC_UPDATE_CACHE_DIR` | optional; defaults to `C:\Users\joe70\MSC\runtime\update-cache` |

Keep `MSC_AUTO_DEPLOY_ENABLED` and `MSC_STAGE_CLIENT_UPDATES` unset/false until the self-hosted runner and live compose path are confirmed.

For the live Unraid/Tower lane, use the `msc-unraid-deploy` self-hosted runner. The relevant repository variables are:

| Variable | Purpose |
| --- | --- |
| `MSC_UNRAID_AUTO_DEPLOY_ENABLED` | Allows the CI-approved runtime commit to deploy to Tower after the Unraid runner is proven. |
| `MSC_UNRAID_DEPLOY_ROOT` | Git-backed MSC deployment root on Tower. |
| `MSC_UNRAID_DEPLOY_COMPOSE_FILE` | Usually `deploy/unraid/compose.yml` under that root. |
| `MSC_UNRAID_DEPLOY_ENV_FILE` | Host-local untracked `deploy/unraid/.env`. |
| `MSC_UNRAID_UPDATE_STATE_DIR` | Usually `${MSC_DATA_ROOT}/update-state`. |
| `MSC_UNRAID_STAGE_CLIENT_UPDATES` | Allows verified Windows/Android artifacts to be staged into Tower's update cache. |
| `MSC_UNRAID_DATA_ROOT` | Usually `/mnt/user/appdata/msc`; optional when the deployment default is correct. |
| `MSC_UNRAID_UPDATE_CACHE_DIR` | Optional explicit cache override; defaults to `${MSC_DATA_ROOT}/update-cache`. |

These switches are intentionally separate: runtime deployment and native-client artifact staging can be enabled/tested independently.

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

## Runtime update flow

```text
merge to main
    |
    v
integrated tests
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

## Desktop and Android client builds

Most visible MSC changes are server/UI changes. Both native apps are thin shells around the live MSC Control Center, so normal dashboard/UI changes appear after the runtime updates without replacing the EXE/APK.

When native code changes, the client workflows build and verify new binaries. Verified artifacts can be staged on either supported deployment host:

- Windows runner: set `MSC_STAGE_CLIENT_UPDATES=true`; the workflow uses `ops/auto-update/stage-client-artifact.ps1`.
- Unraid runner: set `MSC_UNRAID_STAGE_CLIENT_UPDATES=true`; the workflow uses `ops/auto-update/stage-client-artifact.sh` and writes to `${MSC_DATA_ROOT}/update-cache` (or `MSC_UNRAID_UPDATE_CACHE_DIR` when explicitly configured).

Both staging tools:

- require a SHA-256 sidecar;
- recalculate and compare the artifact hash before publishing;
- copy only a known desktop EXE or Android APK lane;
- preserve versioned client filenames;
- write a small `latest.json` receipt containing version, hash, size, and download path;
- optionally retain the Android signature-verification report.

Master mounts the deployment host's update cache **read-only** at `/update-cache`. `/api/update/status` exposes metadata about staged clients, and the only binary download routes are:

```text
/api/update/download/desktop
/api/update/download/android
```

No arbitrary filesystem path is accepted by those routes.

### Client trust model

- Native clients ask MSC's Update Center for version/build metadata; they do not carry private GitHub credentials.
- A staged client build has already been built/verified by GitHub Actions and SHA-256 verified again on the MSC host before it becomes downloadable.
- The Android v1.4.1+ client downloads through its authenticated Connector session, verifies the exact staged APK SHA-256 locally, then writes it into an Android `PackageInstaller` session.
- Windows EXE replacement is a **prompted** native update path, not silent replacement.
- Android installation is **not silent**: the OS/package-installer confirmation remains authoritative unless the device is separately provisioned with system/device-owner privileges.
- App replacement preserves SharedPreferences and the Android Keystore entry when the package name and signing certificate remain unchanged.

### v1.3 bootstrap note

The installed v1.3 Android shell only had update awareness; it did not contain a native APK download/installer implementation. Therefore the first upgrade from v1.3 to a build that contains the new updater is a one-time owner-confirmed/manual APK install. After v1.4.1 is installed, later staged releases can use the verified in-app handoff described above.

The current update manifest is `config/msc-update-manifest.json`.
