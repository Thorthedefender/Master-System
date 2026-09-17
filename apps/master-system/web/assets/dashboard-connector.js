(() => {
  const connector = document.getElementById('node-connector');
  const topology = connector?.parentElement;
  if (!connector || !topology) return;

  const setConnector = (state, label, detail) => {
    connector.dataset.state = state;
    const title = connector.querySelector('h3');
    const stateEl = connector.querySelector('[data-role="state"]');
    const detailEl = connector.querySelector('[data-role="detail"]');
    if (title) title.textContent = 'Secure Connector';
    if (stateEl) stateEl.textContent = label;
    if (detailEl) detailEl.textContent = detail;
    const links = connector.querySelector('.node-links');
    if (links) links.innerHTML = '<a class="inspect" href="/master/connector">Open Connector →</a><a href="/master/notifications">Notifications</a><a href="/master/remote">Remote</a>';
  };

  const notificationNode = document.createElement('article');
  notificationNode.className = 'node';
  notificationNode.id = 'node-notifications';
  notificationNode.dataset.state = 'offline';
  notificationNode.innerHTML = '<div class="node-head"><div><span class="label">Signal</span><h3>Notification Fabric</h3></div><span class="node-state" data-role="state">OFFLINE</span></div><p data-role="detail">Waiting for trusted device inbox…</p><div class="node-links"><a class="inspect" href="/master/notifications">Open notifications →</a><a href="/master/connector">Delivery edge</a></div>';
  topology.appendChild(notificationNode);

  const setNotifications = (state, label, detail) => {
    notificationNode.dataset.state = state;
    notificationNode.querySelector('[data-role="state"]').textContent = label;
    notificationNode.querySelector('[data-role="detail"]').textContent = detail;
  };

  async function json(url) {
    const r = await fetch(url, {cache:'no-store'});
    let p = {};
    try { p = await r.json(); } catch (_) {}
    if (!r.ok) throw Object.assign(new Error(p.error || `HTTP ${r.status}`), {status:r.status, payload:p});
    return p;
  }

  Promise.allSettled([
    json('/api/connector/me'),
    json('/api/connector/notifications?limit=200'),
    json('/api/connector-admin/state')
  ]).then(([meResult, inboxResult, adminResult]) => {
    if (meResult.status === 'fulfilled') {
      const session = meResult.value.session || {};
      const role = session.role || 'trusted device';
      if (adminResult.status === 'fulfilled') {
        const s = adminResult.value.summary || {};
        setConnector('online', 'ONLINE', `${s.active_devices || 0} active devices · ${s.active_sessions || 0} sessions · ${role}`);
      } else {
        setConnector('online', 'ONLINE', `Authenticated edge · ${role} · Connector admin restricted to owner desktop`);
      }
    } else {
      setConnector('degraded', 'DIRECT', 'This dashboard was opened outside the Secure Connector session boundary.');
    }

    if (inboxResult.status === 'fulfilled') {
      const items = inboxResult.value.items || [];
      const unread = items.filter(x => !x.acknowledged_at);
      const urgent = unread.filter(x => ['warning','critical'].includes(String(x.severity || '').toLowerCase()));
      setNotifications('online', 'ONLINE', `${unread.length} unread · ${urgent.length} urgent · ${items.length} visible to this device`);
    } else {
      setNotifications('degraded', 'RESTRICTED', 'Trusted notification inbox requires a Connector-authenticated device session.');
    }
  });
})();
