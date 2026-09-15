(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const when = value => {
    if (!value) return '—';
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleString();
  };

  async function req(url) {
    const response = await fetch(url, {cache: 'no-store'});
    let payload = {};
    try { payload = await response.json(); } catch (_) {}
    if (!response.ok) throw new Error(payload.detail || payload.error || `${response.status} ${response.statusText}`);
    return payload;
  }

  function renderAdapterCounts(summary) {
    const counts = summary.by_adapter || {};
    const labels = {
      'person-store': 'Person',
      'growth-engine': 'Growth',
      'knowledge-fabric': 'Knowledge',
      'calibration-candidate-registry': 'Calibration candidates',
      'project-artifact-archive': 'Archive'
    };
    $('adapter-counts').innerHTML = Object.entries(labels).map(([key,label]) => `<a class="mini lane-link" href="/master/node?node=adapter&adapter=${encodeURIComponent(key)}"><span>${esc(label)}</span><strong>${counts[key] || 0}</strong><small>Open adapter →</small></a>`).join('');
  }

  function renderReceipts(receipts) {
    $('receipts').innerHTML = receipts.length ? receipts.map(row => `<a class="receipt-row" href="/master/node?node=receipt&id=${encodeURIComponent(row.receipt_id)}"><div><strong>${esc(row.adapter_id)}</strong><span>${esc(row.source_project || row.source_name || row.job_id)}</span></div><div><span>${esc(row.person_ref || 'shared / unassigned')}</span><small class="mono">${esc(row.route)}</small></div><div><span>${esc(row.size_bytes)} bytes</span><small>${esc(when(row.received_at))}</small></div><b>${esc(row.receipt_id)} →</b></a>`).join('') : '<div class="notice">No sandbox receipts yet. Approve an ingest artifact and dispatch it from the Ingest Control Center.</div>';
  }

  async function refresh() {
    $('status').textContent = 'Refreshing receipt sandbox…';
    try {
      const [summary, receipts] = await Promise.all([
        req('/api/sandbox/summary'),
        req('/api/sandbox/receipts?limit=200')
      ]);
      $('mode').textContent = 'ONLINE · NON-AUTHORITATIVE';
      $('receipt-count').textContent = summary.receipts_total ?? 0;
      $('people-count').textContent = summary.people_seen ?? 0;
      $('write-state').textContent = summary.authoritative_writes ? 'ENABLED' : 'DISABLED';
      $('write-state').className = `value ${summary.authoritative_writes ? 'bad' : 'ok'}`;
      renderAdapterCounts(summary);
      renderReceipts(receipts.receipts || []);
      $('status').textContent = 'Sandbox receipts and adapter lanes are individually drillable.';
    } catch (error) {
      $('mode').textContent = 'OFFLINE';
      $('status').textContent = `Receipt sandbox unavailable: ${error.message}`;
    }
  }

  $('refresh').addEventListener('click', refresh);
  refresh();
})();
