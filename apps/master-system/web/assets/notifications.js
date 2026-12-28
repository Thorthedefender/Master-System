(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const stamp = value => {
    if (typeof value !== 'number' || !Number.isFinite(value) || value <= 0) return '—';
    const d = new Date(value * 1000);
    return Number.isNaN(d.getTime()) ? '—' : d.toLocaleString();
  };
  async function req(url, options={}) {
    const response = await fetch(url, {cache:'no-store', ...options});
    let payload = {};
    try { payload = await response.json(); } catch (_) {}
    if (!response.ok) throw new Error('Notification request failed.');
    return payload;
  }
  const post = (url, body={}) => req(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
  let session = null;
  let items = [];
  let usable = false;
  let acknowledgmentPending = false;
  let refreshRevision = 0;
  let activeReads = 0;
  async function inboxRead(url) {
    activeReads++;
    try { return await req(url); }
    finally { activeReads--; }
  }
  const filters = () => ({
    query: $('inbox-query').value.trim().toLowerCase(),
    state: $('inbox-state').value,
    severity: $('inbox-severity').value
  });
  const filtered = f => !!f.query || f.state !== 'all' || f.severity !== 'all';
  function subset(f) {
    return items.filter(x =>
      (f.state === 'all' || (f.state === 'unread' ? x.acknowledged_at === null : x.acknowledged_at !== null)) &&
      (f.severity === 'all' || x.severity === f.severity) &&
      (!f.query || [x.title, x.body, x.event_type, x.entity_ref].some(value =>
        typeof value === 'string' && value.toLowerCase().includes(f.query))));
  }
  function validateInbox(me, inbox) {
    if (!me || me.ok !== true || !me.session || typeof me.session !== 'object' ||
        Array.isArray(me.session) || typeof me.session.device_id !== 'string' || !me.session.device_id ||
        !inbox || inbox.ok !== true || !Array.isArray(inbox.items) ||
        inbox.items.length > 200 || inbox.count !== inbox.items.length) {
      throw new Error('Incomplete notification response');
    }
    const seen = new Set();
    for (const x of inbox.items) {
      if (!x || typeof x.notification_id !== 'string' || !x.notification_id ||
          seen.has(x.notification_id) || typeof x.severity !== 'string' ||
          !(x.acknowledged_at === null || Number.isSafeInteger(x.acknowledged_at))) {
        throw new Error('Invalid notification record');
      }
      seen.add(x.notification_id);
    }
  }
  function clearInbox(text) {
    usable = false; session = null; items = [];
    for (const id of ['m-visible','m-unread','m-urgent','m-role']) setMetric(id, '—');
    $('device-name').textContent = 'Device session unavailable';
    $('device-fingerprint').textContent = '—';
    $('capabilities').textContent = 'Capabilities unavailable';
    $('items').innerHTML = '<div class="empty">'+esc(text)+'</div>';
    $('inbox-results').textContent = 'Inbox count unavailable.';
    $('ack-all').disabled = true;
  }

  function setMessage(text, tone='') {
    const el = $('message'); el.textContent = text; el.className = `notice ${tone}`.trim();
  }
  function setStatus(text, tone='good') {
    const el = $('status'); el.textContent = text; el.className = `pill ${tone}`;
  }
  function setMetric(id, value, tone='') {
    const el = $(id); el.textContent = value; el.className = `value ${tone}`.trim();
  }
  function renderSession() {
    const s = session || {};
    $('device-name').textContent = s.device_name || 'Authenticated MSC device';
    $('device-fingerprint').textContent = s.fingerprint_sha256 || '—';
    $('capabilities').textContent = `Capabilities · ${(s.capabilities || []).join(' · ') || 'none'}`;
    setMetric('m-role', s.role || '—');
  }
  function renderItems() {
    if (!usable) return;
    const f = filters(), shown = subset(f);
    const unread = items.filter(x => x.acknowledged_at === null);
    const urgent = unread.filter(x => ['warning','critical'].includes(String(x.severity || '').toLowerCase()));
    setMetric('m-visible', items.length);
    setMetric('m-unread', unread.length, unread.length ? 'warn' : 'ok');
    setMetric('m-urgent', urgent.length, urgent.length ? 'warn' : 'ok');
    $('inbox-results').textContent = `Showing ${shown.length} of ${items.length} loaded notification(s). Search and filters apply only to the latest 200 loaded records.`;
    $('ack-all').disabled = acknowledgmentPending || filtered(f) || !unread.length;
    $('items').innerHTML = shown.length ? shown.map(x => {
      const severity = String(x.severity || 'info').toLowerCase();
      const acked = x.acknowledged_at !== null;
      return `<article class="notice-item ${esc(severity)} ${acked ? 'acked' : ''}">
        <div class="rail"></div><div><div class="notice-head"><div class="notice-title">${esc(x.title)}</div><div class="notice-meta">${esc(severity.toUpperCase())} · ${esc(stamp(x.created_at))}</div></div>
        <div class="notice-body">${esc(x.body || '')}</div><div class="notice-meta">${esc(x.event_type || 'system.notice')}${x.entity_ref ? ` · ${esc(x.entity_ref)}` : ''}${acked ? ` · acknowledged ${esc(stamp(x.acknowledged_at))}` : ''}</div></div>
        <div class="actions">${acked ? '<span class="pill good">ACKED</span>' : `<button class="btn" data-ack="${esc(x.notification_id)}">Acknowledge</button>`}</div></article>`;
    }).join('') : '<div class="empty">'+(items.length ? 'No loaded notifications match your filters.' : 'No notifications returned for this device.')+'</div>';
    document.querySelectorAll('[data-ack]').forEach(btn => {
      btn.disabled = acknowledgmentPending;
      btn.onclick = async () => {
        if (!usable || acknowledgmentPending || !subset(filters()).some(x => x.notification_id === btn.dataset.ack && x.acknowledged_at === null)) return;
        acknowledgmentPending = true;
        renderItems();
        try {
          await post(`/api/connector/notifications/${encodeURIComponent(btn.dataset.ack)}/ack`, {});
          await refresh(true);
        } catch (error) { setMessage('Acknowledgment failed. Refresh to verify the current state.', 'bad'); }
        finally { acknowledgmentPending = false; renderItems(); }
      };
    });
  }
  async function refresh(quiet=false) {
    const revision = ++refreshRevision;
    clearInbox('Refreshing the notification inbox…');
    setStatus('LOADING', 'warn');
    try {
      if (!quiet) setMessage('Refreshing trusted notification inbox…');
      const [me, inbox] = await Promise.all([inboxRead('/api/connector/me'), inboxRead('/api/connector/notifications?limit=200')]);
      if (revision !== refreshRevision) return;
      validateInbox(me, inbox);
      session = me.session;
      items = inbox.items;
      usable = true;
      renderSession(); renderItems();
      setStatus('ONLINE', 'good');
      if (!quiet) setMessage(`${items.filter(x => x.acknowledged_at === null).length} unread notification(s) among loaded records.`, 'good');
    } catch (error) {
      if (revision !== refreshRevision) return;
      clearInbox('Notification relay unavailable.');
      setStatus('OFFLINE', 'bad');
      setMessage('Notification relay unavailable.', 'bad');
    }
  }
  $('inbox-query').oninput = renderItems;
  $('inbox-state').onchange = renderItems;
  $('inbox-severity').onchange = renderItems;
  $('inbox-clear').onclick = () => {
    $('inbox-query').value = '';
    $('inbox-state').value = 'all';
    $('inbox-severity').value = 'all';
    renderItems();
  };
  $('refresh').onclick = () => refresh();
  $('ack-all').onclick = async () => {
    if (!usable || acknowledgmentPending || filtered(filters())) return;
    const pending = items.filter(x => x.acknowledged_at === null);
    if (!pending.length) return setMessage('Nothing visible needs acknowledgment.', 'good');
    acknowledgmentPending = true;
    renderItems();
    try {
      for (const item of pending) await post(`/api/connector/notifications/${encodeURIComponent(item.notification_id)}/ack`, {});
      await refresh(true); setMessage(`Acknowledged ${pending.length} notification(s) on this device.`, 'good');
    } catch (error) { setMessage('Bulk acknowledgment stopped. Refresh to verify the current state.', 'bad'); }
    finally { acknowledgmentPending = false; renderItems(); }
  };
  refresh();
  // Do not stack background requests behind a slow response or poll a hidden tab.
  // Manual refresh retains its existing ability to supersede stale results.
  setInterval(() => {
    if (!document.hidden && activeReads === 0 && !acknowledgmentPending) refresh(true);
  }, 10000);
})();
