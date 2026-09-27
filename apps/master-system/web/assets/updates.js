(() => {
  const $ = id => document.getElementById(id);
  const short = value => value ? String(value).slice(0, 12) : '—';
  const stamp = value => {
    if (!value) return '—';
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleString();
  };
  const bytes = value => {
    const n = Number(value || 0);
    if (!n) return '—';
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
    return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  };
  const tone = state => {
    const s = String(state || '').toUpperCase();
    if (['CURRENT','ONLINE','READY','SUCCESS','UPDATE_AWARENESS_ENABLED'].includes(s)) return 'good';
    if (['UPDATE_AVAILABLE','DEPLOYING','NOT_CONNECTED','UNKNOWN','PROMPTED_NATIVE_UPDATE'].includes(s)) return 'warn';
    if (['ERROR','DIVERGED','BLOCKED_DIRTY','FAILED'].includes(s)) return 'bad';
    return '';
  };
  const clientState = client => {
    const s = String(client?.status || 'unknown').replaceAll('-', '_').toUpperCase();
    if (s === 'UPDATE_AWARENESS_ENABLED') return {label:'AWARE', tone:'good'};
    if (s === 'CLIENT_UPDATER_NOT_YET_ENABLED') return {label:'PLANNED', tone:'warn'};
    return {label:s.replaceAll('_',' '), tone:tone(s)};
  };

  let timer = null;

  function renderArtifact(platform, artifact) {
    const label = platform === 'desktop' ? 'EXE' : 'APK';
    const note = $(`${platform}-artifact`);
    const link = $(`${platform}-download`);
    if (!note || !link) return;
    if (artifact?.available) {
      note.className = 'micro client-ready';
      note.textContent = `${label} staged · v${artifact.version || '—'} · ${bytes(artifact.size_bytes)} · SHA ${short(artifact.sha256)}`;
      link.href = artifact.download_url || `/api/update/download/${platform}`;
      link.hidden = false;
      link.textContent = `Download ${label}`;
      link.setAttribute('download', artifact.filename || '');
    } else {
      note.className = 'micro client-missing';
      note.textContent = `No verified ${label} is staged on this MSC host yet.`;
      link.hidden = true;
      link.removeAttribute('href');
    }
  }

  async function load() {
    $('message').textContent = 'Reading updater state…';
    const response = await fetch('/api/update/status', {cache:'no-store'});
    if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
    const data = await response.json();
    const runtime = data.runtime || {};
    const manifest = data.manifest || {};
    const clients = data.clients || {};
    const desktop = manifest.desktop || {};
    const android = manifest.android || {};
    const state = String(data.status || 'UNKNOWN').toUpperCase();
    const stateTone = tone(state);
    const desktopState = clientState(desktop);
    const androidState = clientState(android);

    $('status').textContent = state.replaceAll('_', ' ');
    $('status').className = `big ${stateTone}`.trim();
    $('core-state').textContent = state.replaceAll('_', ' ');
    $('overall').textContent = state;
    $('overall').className = `pill ${stateTone}`.trim();
    $('deployed').textContent = short(runtime.deployed_sha || runtime.local_sha);
    $('approved').textContent = short(runtime.approved_sha);
    $('last-check').textContent = stamp(runtime.last_check);
    $('last-deploy').textContent = stamp(runtime.last_deploy);
    $('health-url').textContent = runtime.health_url || 'Not published yet';
    $('checker-detail').textContent = data.checker?.detail || 'No pull-check result has been published yet.';
    $('state-bridge').textContent = data.state_connected
      ? 'Tower updater state is visible to the Control Center.'
      : 'Tower updater state is not connected yet. The updater can still be built/configured before activation.';
    const continuity = data.connector_continuity || {};
    $('connector-continuity').textContent = continuity.ok === true
      ? `Verified · ${continuity.before_active ?? '—'} active device(s) before · ${continuity.after_active ?? '—'} after`
      : continuity.ok === false
        ? `FAILED · missing enrolled-device continuity: ${JSON.stringify(continuity.missing || [])}`
        : 'No completed continuity comparison has been published yet.';

    $('runtime-badge').textContent = state;
    $('runtime-badge').className = `badge ${stateTone}`.trim();
    $('runtime-version').textContent = short(runtime.deployed_sha) || 'deploy-approved';
    const deploymentState=String(runtime.deployment_status||'').toUpperCase();
    const deployFailure=String(runtime.deployment_failure_phase||'').trim();
    const deployDetail=String(runtime.deployment_detail||'').trim();
    const prebuildTail=String(runtime.prebuild_log_tail||'').trim();
    const deployTail=String(runtime.deploy_failure_log_tail||'').trim();
    const prebuildSummary=prebuildTail
      ? prebuildTail.split('\n').slice(-8).join(' | ').slice(-1800)
      : '';
    const deploySummary=deployTail
      ? deployTail.split('\n').slice(-12).join(' | ').slice(-2600)
      : '';
    $('runtime-detail').textContent = data.state_connected
      ? (deployFailure
          ? `Deploy ${deploymentState||'ERROR'} · phase ${deployFailure} · attempted ${short(runtime.deployment_attempted_sha)||'—'} · rollback ${short(runtime.deployment_rollback_sha)||short(runtime.deployed_sha)||'—'} · ${deployDetail||'no detail published'}${prebuildSummary?' · build: '+prebuildSummary:''}${deploySummary?' · runtime: '+deploySummary:''} · approved ${short(runtime.approved_sha)} · local ${short(runtime.local_sha)}`
          : `Channel ${data.channel || 'deploy-approved'} · approved ${short(runtime.approved_sha)} · local ${short(runtime.local_sha)}`)
      : 'Waiting for Tower updater state to be mounted into MSC.';

    $('desktop-version').textContent = desktop.version || clients.desktop?.version || '—';
    $('desktop-badge').textContent = desktopState.label;
    $('desktop-badge').className = `badge ${desktopState.tone}`.trim();
    $('desktop-detail').textContent = desktop.status === 'update-awareness-enabled'
      ? 'The Windows shell asks MSC for its current desktop version. When a verified EXE is staged locally, MSC exposes it from the private update cache.'
      : desktop.status === 'client-updater-not-yet-enabled'
        ? 'The desktop shell loads live MSC UI automatically; replacing the native EXE will use a prompted updater in a later step.'
        : (desktop.status || 'No desktop update metadata.');
    renderArtifact('desktop', clients.desktop);

    $('android-version').textContent = android.version || clients.android?.version || '—';
    $('android-badge').textContent = androidState.label;
    $('android-badge').className = `badge ${androidState.tone}`.trim();
    $('android-detail').textContent = android.status === 'verified-android-install-enabled' || android.status === 'v1.4.1-update-handoff-fix'
      ? 'The Android shell prefers the verified staged APK, re-checks its SHA-256 locally, and hands it to Android PackageInstaller. Android confirmation remains required.'
      : android.status === 'update-awareness-enabled'
        ? 'The Android shell asks MSC for its current APK version. A verified staged APK can be downloaded locally; Android still owns the installation confirmation.'
        : android.status === 'client-updater-not-yet-enabled'
          ? 'The Android shell loads live MSC UI automatically; native APK replacement remains a prompted Android install flow.'
          : (android.status || 'No Android update metadata.');
    renderArtifact('android', clients.android);

    $('last-refresh').textContent = new Date().toLocaleTimeString();
    const clientReady = Number(Boolean(clients.desktop?.available)) + Number(Boolean(clients.android?.available));
    $('message').textContent = data.state_connected
      ? (deployFailure
          ? `Deployment issue: ${deployFailure} · ${deployDetail||deploymentState||'inspect host deployment state'}.`
          : `Update telemetry is live. Runtime deployment remains host-side and fail-closed. ${clientReady}/2 native client builds are staged.`)
      : `Update Center is online, but the Tower updater has not published runtime state yet. ${clientReady}/2 native client builds are staged.`;
  }

  function toggleAuto() {
    if (timer) {
      clearInterval(timer);
      timer = null;
      $('auto').textContent = 'Auto refresh: off';
      return;
    }
    timer = setInterval(() => load().catch(() => {}), 20000);
    $('auto').textContent = 'Auto refresh: 20s';
  }

  $('refresh').onclick = () => load().catch(err => $('message').textContent = `Update status failed: ${err.message}`);
  $('auto').onclick = toggleAuto;
  timer = setInterval(() => load().catch(() => {}), 20000);
  load().catch(err => $('message').textContent = `Initial update status failed: ${err.message}`);
})();
