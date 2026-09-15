(() => {
  const $ = id => document.getElementById(id);
  const esc = x => String(x ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const stamp = value => {
    if (!value) return '—';
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleString();
  };
  const number = value => Number.isFinite(Number(value)) ? Number(value) : 0;

  async function req(url, options = {}) {
    const response = await fetch(url, {cache: 'no-store', ...options});
    let payload = {};
    try { payload = await response.json(); } catch (_) {}
    if (!response.ok) throw new Error(payload.detail || payload.error || `${response.status} ${response.statusText}`);
    return payload;
  }
  const post = (url, body = {}) => req(url, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body)
  });

  let autoTimer = null;
  let lastRefresh = null;

  function setNode(id, state, detail) {
    const root = $(id);
    if (!root) return;
    root.dataset.state = state;
    const badge = root.querySelector('[data-role="state"]');
    const text = root.querySelector('[data-role="detail"]');
    if (badge) badge.textContent = state.toUpperCase();
    if (text) text.textContent = detail;
  }

  function metric(id, value, tone = '') {
    const root = $(id);
    if (!root) return;
    root.textContent = value;
    root.className = `value ${tone}`.trim();
  }

  function activityItem(kind, title, detail, at, tone = '') {
    return `<div class="activity-item"><span class="activity-dot ${tone}"></span><div><strong>${esc(title)}</strong><span>${esc(detail)}</span><small>${esc(stamp(at))}</small></div><em>${esc(kind)}</em></div>`;
  }

  function renderActivity(masterDecisions, proposals, ingestEvents, deliveries) {
    const rows = [];
    for (const x of masterDecisions || []) rows.push({
      kind: 'decision', title: `${x.action || 'decision'} · ${x.target || 'Master'}`,
      detail: x.note || 'Owner decision recorded', at: x.created_at, tone: 'good'
    });
    for (const x of proposals || []) rows.push({
      kind: 'proposal', title: x.title || 'Proposal', detail: x.summary || x.status || 'Draft proposal',
      at: x.created_at, tone: 'warn'
    });
    for (const x of ingestEvents || []) rows.push({
      kind: 'ingest', title: x.event_type || 'Ingest event', detail: x.artifact_id || x.job_id || 'ingest',
      at: x.created_at, tone: x.event_type === 'SCANNER_ERROR' ? 'bad' : ''
    });
    for (const x of deliveries || []) rows.push({
      kind: 'delivery', title: `${x.status || 'delivery'} · ${x.adapter_id || 'adapter'}`,
      detail: x.receipt_id ? `receipt ${x.receipt_id}` : (x.error || x.artifact_id || 'handoff attempt'),
      at: x.updated_at || x.created_at, tone: x.status === 'DELIVERED' ? 'good' : (x.status === 'FAILED' ? 'bad' : 'warn')
    });
    rows.sort((a, b) => String(b.at || '').localeCompare(String(a.at || '')));
    $('activity').innerHTML = rows.length
      ? rows.slice(0, 18).map(x => activityItem(x.kind, x.title, x.detail, x.at, x.tone)).join('')
      : '<div class="notice">No recent activity is available yet.</div>';
    metric('event-count', rows.length);
  }

  function renderAttention(queue, ready, adapters, deliveries) {
    const items = [];
    const review = number(queue?.artifacts_review_required);
    const quarantine = number(queue?.artifacts_quarantine);
    const approved = (ready || []).length;
    const blocked = (adapters || []).filter(x => !x.configured).length;
    const failedDeliveries = (deliveries || []).filter(x => x.status === 'FAILED').length;
    if (review) items.push(['Review required', `${review} staged artifact${review === 1 ? '' : 's'} need a decision.`, '/master/ingest', 'warn']);
    if (quarantine) items.push(['Quarantine', `${quarantine} artifact${quarantine === 1 ? '' : 's'} could not be routed safely.`, '/master/ingest', 'bad']);
    if (approved) items.push(['Ready for handoff', `${approved} approved artifact${approved === 1 ? '' : 's'} await downstream delivery.`, '/master/ingest', 'good']);
    if (blocked) items.push(['Adapters blocked', `${blocked} downstream adapter${blocked === 1 ? '' : 's'} are not configured.`, '/master/ingest', 'warn']);
    if (failedDeliveries) items.push(['Delivery failures', `${failedDeliveries} recorded handoff attempt${failedDeliveries === 1 ? '' : 's'} failed.`, '/master/ingest', 'bad']);
    $('attention').innerHTML = items.length
      ? items.map(([title, text, href, tone]) => `<a class="attention-row ${tone}" href="${href}"><strong>${esc(title)}</strong><span>${esc(text)}</span><b>Open →</b></a>`).join('')
      : '<div class="notice">No current items require operator attention.</div>';
  }

  function renderAdapters(adapters) {
    $('adapters').innerHTML = (adapters || []).length
      ? adapters.map(x => `<div class="adapter-row"><div><strong>${esc(x.title || x.adapter_id)}</strong><span>${esc((x.domains || []).join(' · '))}</span></div><b class="${x.configured ? 'good' : 'warn'}">${x.configured ? 'READY' : 'BLOCKED'}</b></div>`).join('')
      : '<div class="notice">No adapter status is available.</div>';
  }

  async function refresh({quiet = false} = {}) {
    if (!quiet) $('message').textContent = 'Refreshing dashboard…';
    const results = await Promise.allSettled([
      req('/api/master/status'),
      req('/api/master/health'),
      req('/api/master/decisions'),
      req('/api/master/proposals'),
      req('/api/ingest/summary'),
      req('/api/ingest/adapters'),
      req('/api/ingest/ready?limit=100'),
      req('/api/ingest/events'),
      req('/api/ingest/deliveries?limit=100')
    ]);
    const val = index => results[index].status === 'fulfilled' ? results[index].value : null;
    const master = val(0);
    const health = val(1);
    const decisions = val(2)?.items || [];
    const proposals = val(3)?.items || [];
    const ingest = val(4);
    const adapters = val(5)?.adapters || [];
    const ready = val(6)?.envelopes || [];
    const events = val(7)?.events || [];
    const deliveries = val(8)?.deliveries || [];
    const queue = ingest?.queue || {};

    const masterOnline = Boolean(master);
    const ingestOnline = Boolean(ingest);
    const healthState = health?.overall || health?.run?.status || master?.health?.status || 'unknown';
    const configuredAdapters = adapters.filter(x => x.configured).length;
    const delivered = deliveries.filter(x => x.status === 'DELIVERED').length;

    metric('system-state', masterOnline && ingestOnline ? 'ONLINE' : masterOnline ? 'DEGRADED' : 'OFFLINE', masterOnline && ingestOnline ? 'ok' : 'warn');
    metric('review-count', number(queue.artifacts_review_required), number(queue.artifacts_review_required) ? 'warn' : 'ok');
    metric('ready-count', ready.length, ready.length ? 'warn' : 'ok');
    metric('adapter-count', `${configuredAdapters}/${adapters.length || 5}`, configuredAdapters ? 'ok' : 'warn');
    metric('receipt-count', delivered, delivered ? 'ok' : '');

    setNode('node-master', masterOnline ? 'online' : 'offline', masterOnline ? `${master.current_version || 'runtime'} · health ${healthState}` : 'Master API unavailable');
    setNode('node-ingest', ingestOnline ? 'online' : 'offline', ingestOnline ? `${number(queue.jobs_total)} jobs · ${number(queue.artifacts_review_required)} review` : 'Ingest API unavailable');
    setNode('node-adapters', configuredAdapters ? 'online' : 'blocked', `${configuredAdapters}/${adapters.length || 5} configured · ${ready.length} ready`);
    setNode('node-connector', 'paused', 'Connector intentionally parked for this build');

    $('runtime-note').textContent = masterOnline
      ? `Master ${master.current_version || 'runtime'} · ${master.route_count ?? '—'} routes · safe mode ${String(master.safe_mode)}`
      : 'Master runtime status is unavailable.';
    $('ingest-note').textContent = ingestOnline
      ? `Ingest ${ingest.mode || 'STAGE_ONLY'} · ${number(queue.jobs_total)} jobs · ${number(queue.artifacts_quarantine)} quarantine`
      : 'Ingest is unavailable; its dedicated UI can still fall back to fixture mode.';

    renderAdapters(adapters);
    renderAttention(queue, ready, adapters, deliveries);
    renderActivity(decisions, proposals, events, deliveries);

    lastRefresh = new Date();
    $('last-refresh').textContent = lastRefresh.toLocaleTimeString();
    $('overall').textContent = masterOnline && ingestOnline ? 'ONLINE · LIVE' : masterOnline ? 'DEGRADED' : 'OFFLINE';
    $('overall').dataset.state = masterOnline && ingestOnline ? 'online' : 'degraded';
    if (!quiet) $('message').textContent = masterOnline && ingestOnline
      ? 'Dashboard is reading live Master and ingest state.'
      : masterOnline ? 'Master is online; one or more integrated services are unavailable.' : 'Master runtime is unavailable.';
  }

  async function runHealth() {
    $('message').textContent = 'Running Master health check…';
    try {
      const x = await post('/api/master/health', {});
      $('message').textContent = `Master health: ${x.overall || x.run?.status || 'complete'}.`;
      await refresh({quiet: true});
    } catch (error) {
      $('message').textContent = `Health check failed: ${error.message}`;
    }
  }

  async function scanIngest() {
    $('message').textContent = 'Scanning ingest drop…';
    try {
      const x = await post('/api/ingest/scan', {});
      const processed = (x.processed || []).length;
      const errors = (x.errors || []).length;
      $('message').textContent = `Ingest scan complete · ${processed} processed · ${errors} errors.`;
      await refresh({quiet: true});
    } catch (error) {
      $('message').textContent = `Ingest scan unavailable: ${error.message}`;
    }
  }

  function toggleAuto() {
    if (autoTimer) {
      clearInterval(autoTimer);
      autoTimer = null;
      $('auto').textContent = 'Auto refresh: off';
      return;
    }
    autoTimer = setInterval(() => refresh({quiet: true}).catch(() => {}), 15000);
    $('auto').textContent = 'Auto refresh: 15s';
  }

  $('refresh').onclick = () => refresh().catch(e => $('message').textContent = `Refresh failed: ${e.message}`);
  $('health').onclick = runHealth;
  $('scan').onclick = scanIngest;
  $('auto').onclick = toggleAuto;
  refresh().catch(e => $('message').textContent = `Initial load failed: ${e.message}`);
})();
