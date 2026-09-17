(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const stamp = value => {
    if (!value) return '—';
    const d = new Date(Number(value) * 1000);
    return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleString();
  };
  async function req(url, options={}) {
    const response = await fetch(url, {cache:'no-store', ...options});
    let payload = {};
    try { payload = await response.json(); } catch (_) {}
    if (!response.ok) throw new Error(payload.detail || payload.error || `${response.status} ${response.statusText}`);
    return payload;
  }
  const post = (url, body={}) => req(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
  let session = null;
  let items = [];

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
    const unread = items.filter(x => !x.acknowledged_at);
    const urgent = unread.filter(x => ['warning','critical'].includes(String(x.severity || '').toLowerCase()));
    setMetric('m-visible', items.length);
    setMetric('m-unread', unread.length, unread.length ? 'warn' : 'ok');
    setMetric('m-urgent', urgent.length, urgent.length ? 'warn' : 'ok');
    $('items').innerHTML = items.length ? items.map(x => {
      const severity = String(x.severity || 'info').toLowerCase();
      const acked = !!x.acknowledged_at;
      return `<article class="notice-item ${esc(severity)} ${acked ? 'acked' : ''}">
        <div class="rail"></div><div><div class="notice-head"><div class="notice-title">${esc(x.title)}</div><div class="notice-meta">${esc(severity.toUpperCase())} · ${esc(stamp(x.created_at))}</div></div>
        <div class="notice-body">${esc(x.body || '')}</div><div class="notice-meta">${esc(x.event_type || 'system.notice')}${x.entity_ref ? ` · ${esc(x.entity_ref)}` : ''}${acked ? ` · acknowledged ${esc(stamp(x.acknowledged_at))}` : ''}</div></div>
        <div class="actions">${acked ? '<span class="pill good">ACKED</span>' : `<button class="btn" data-ack="${esc(x.notification_id)}">Acknowledge</button>`}</div></article>`;
    }).join('') : '<div class="empty">No notifications are visible to this device.</div>';
    document.querySelectorAll('[data-ack]').forEach(btn => btn.onclick = async () => {
      btn.disabled = true;
      try {
        await post(`/api/connector/notifications/${encodeURIComponent(btn.dataset.ack)}/ack`, {});
        await refresh(true);
      } catch (error) { setMessage(`Acknowledgment failed: ${error.message}`, 'bad'); }
      finally { btn.disabled = false; }
    });
  }
  async function refresh(quiet=false) {
    try {
      if (!quiet) setMessage('Refreshing trusted notification inbox…');
      const [me, inbox] = await Promise.all([req('/api/connector/me'), req('/api/connector/notifications?limit=200')]);
      session = me.session || null;
      items = inbox.items || [];
      renderSession(); renderItems();
      setStatus('ONLINE', 'good');
      if (!quiet) setMessage(`${items.filter(x => !x.acknowledged_at).length} unread notification(s) for this device.`, 'good');
    } catch (error) {
      setStatus('OFFLINE', 'bad');
      setMessage(`Notification relay unavailable: ${error.message}`, 'bad');
    }
  }
  $('refresh').onclick = () => refresh();
  $('ack-all').onclick = async () => {
    const pending = items.filter(x => !x.acknowledged_at);
    if (!pending.length) return setMessage('Nothing visible needs acknowledgment.', 'good');
    $('ack-all').disabled = true;
    try {
      for (const item of pending) await post(`/api/connector/notifications/${encodeURIComponent(item.notification_id)}/ack`, {});
      await refresh(true); setMessage(`Acknowledged ${pending.length} notification(s) on this device.`, 'good');
    } catch (error) { setMessage(`Bulk acknowledgment stopped: ${error.message}`, 'bad'); }
    finally { $('ack-all').disabled = false; }
  };
  refresh();
  setInterval(() => refresh(true), 10000);
})();
