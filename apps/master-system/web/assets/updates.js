(() => {
  const $ = id => document.getElementById(id);
  const short = value => value ? String(value).slice(0, 12) : '—';
  const stamp = value => {
    if (!value) return '—';
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleString();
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

  async function load() {
    $('message').textContent = 'Reading updater state…';
    const response = await fetch('/api/update/status', {cache:'no-store'});
    if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
    const data = await response.json();
    const runtime = data.runtime || {};
    const manifest = data.manifest || {};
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
      ? 'Host updater state is visible to the Control Center.'
      : 'Host state is not connected yet. The updater can still be built/configured before activation.';

    $('runtime-badge').textContent = state;
    $('runtime-badge').className = `badge ${stateTone}`.trim();
    $('runtime-version').textContent = short(runtime.deployed_sha) || 'deploy-approved';
    $('runtime-detail').textContent = data.state_connected
      ? `Channel ${data.channel || 'deploy-approved'} · approved ${short(runtime.approved_sha)} · local ${short(runtime.local_sha)}`
      : 'Waiting for the Windows updater state directory to be mounted into MSC.';

    $('desktop-version').textContent = desktop.version || '—';
    $('desktop-badge').textContent = desktopState.label;
    $('desktop-badge').className = `badge ${desktopState.tone}`.trim();
    $('desktop-detail').textContent = desktop.status === 'update-awareness-enabled'
      ? 'The Windows shell now asks MSC for the current desktop version at startup. Native EXE replacement remains a prompted update step.'
      : desktop.status === 'client-updater-not-yet-enabled'
        ? 'The desktop shell loads live MSC UI automatically; replacing the native EXE will use a prompted updater in a later step.'
        : (desktop.status || 'No desktop update metadata.');

    $('android-version').textContent = android.version || '—';
    $('android-badge').textContent = androidState.label;
    $('android-badge').className = `badge ${androidState.tone}`.trim();
    $('android-detail').textContent = android.status === 'update-awareness-enabled'
      ? 'The Android shell now asks MSC for the current APK version when it connects. Installation remains an Android-approved prompted update flow.'
      : android.status === 'client-updater-not-yet-enabled'
        ? 'The Android shell loads live MSC UI automatically; native APK replacement remains a prompted Android install flow.'
        : (android.status || 'No Android update metadata.');

    $('last-refresh').textContent = new Date().toLocaleTimeString();
    $('message').textContent = data.state_connected
      ? 'Update telemetry is live. Runtime deployment remains host-side and fail-closed.'
      : 'Update Center is online, but the Windows host updater has not published state into the shared directory yet.';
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
