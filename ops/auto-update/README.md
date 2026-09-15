# MSC main auto-update

This layer turns a tested merge to `main` into an automatic local MSC deployment.

## Safety model

- A merge to `main` must first pass the `Ingest Node Tests` workflow.
- Deployment only runs when repository variable `MSC_AUTO_DEPLOY_ENABLED` is exactly `true`.
- Deployment runs on a dedicated Windows self-hosted GitHub Actions runner labeled `msc-deploy`.
- The runner makes outbound connections to GitHub; no inbound internet port is required on the MSC machine.
- The deployment checkout must be clean. Uncommitted local changes cause the update to fail closed.
- Docker Compose configuration is validated before the update.
- Existing Docker named volumes are preserved; the deploy command does not delete volumes.
- The new version must pass the configured HTTP health check within 90 seconds.
- If deployment or health validation fails, the script resets the local deployment checkout to the previous commit, rebuilds that version, and verifies health again.
- Connector repair remains a separate task; auto-update does not add connector-specific mutations.

## One-time Windows setup

Set up one GitHub self-hosted runner for this repository on the MSC Windows machine and give it the custom label:

`msc-deploy`

A dedicated runner service account is preferred. It needs access to the deployment Git checkout and Docker Desktop/Engine, but should not be given unrelated credentials.

Recommended repository variables:

| Variable | Recommended value |
| --- | --- |
| `MSC_AUTO_DEPLOY_ENABLED` | `true` after the runner is tested |
| `MSC_DEPLOY_ROOT` | `C:\Users\joe70\MSC` |
| `MSC_DEPLOY_COMPOSE_FILE` | `C:\Users\joe70\MSC\docker\compose\msc.integrated.yml` once that integrated compose file is synchronized into `main` |
| `MSC_DEPLOY_PROJECT` | `msc` |
| `MSC_DEPLOY_HEALTH_URL` | `http://127.0.0.1:8010/api/health` or the final gateway health endpoint |

Keep `MSC_AUTO_DEPLOY_ENABLED` unset/false until the self-hosted runner and final integrated compose path are confirmed. This prevents a main merge from queueing a deployment against an unprepared machine.

## Update flow

```text
merge to main
    |
    v
Ingest Node Tests
    |
    +-- fail --> no deployment
    |
    v
successful tested commit
    |
    v
Windows msc-deploy runner
    |
    v
fetch + fast-forward local main
    |
    v
docker compose config
    |
    v
docker compose up -d --build
    |
    v
HTTP health gate
    |
    +-- healthy --> record deployed SHA
    |
    +-- unhealthy --> rebuild previous SHA + verify rollback health
```

## Android wrapper

Most MSC changes are server/UI changes. The Android wrapper is a WebView pointed at MSC, so those changes appear automatically after the local MSC deployment; no APK replacement is needed.

Native Android wrapper changes are different. Android normally does not allow a regular app to silently replace itself. The existing Android build lane can produce a new APK when Android source changes, but reliable update installation requires a stable release signing key and an Android-supported install/update path. Do not store signing keys in the repository.
