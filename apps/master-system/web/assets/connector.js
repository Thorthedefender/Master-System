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
  let state = null;
  let identityState = null;

  function setMessage(text, tone='') {
    const el = $('message');
    el.textContent = text;
    el.className = `notice ${tone}`.trim();
  }
  function setMetric(id, value, tone='') {
    const el = $(id);
    el.textContent = value;
    el.className = `value ${tone}`.trim();
  }
  function setStatus(text, tone='good') {
    const el = $('status');
    el.textContent = text;
    el.className = `pill ${tone}`;
  }

  function renderDevices() {
    const devices = state?.devices || [];
    const people = identityState?.people || [];
    const personOptions = people.map(p => `<option value="${esc(p.person_id)}">${esc(p.display_name)} · ${esc(p.person_id)}</option>`).join('');
    $('devices').innerHTML = devices.length ? devices.map(d => `
      <div class="device ${esc(d.status)}">
        <div class="device-head"><div>
          <strong>${esc(d.device_name)}</strong>
          <span>${esc(d.device_class)} · ${esc(d.role)} · ${esc(String(d.status).toUpperCase())}</span>
          <small class="fingerprint">${esc(d.fingerprint_sha256)}</small>
          <small>Profile binding · ${esc(d.person_id || 'unbound')}</small>
          <small>Capabilities · ${esc((d.capabilities || []).join(' · ') || 'none')}</small>
          <small>Created ${esc(stamp(d.created_at))} · last seen ${esc(stamp(d.last_seen_at))}</small>
        </div><div class="actions">
          ${d.status === 'pending' ? `<button class="btn" data-approve="${esc(d.device_id)}" data-role="${esc(d.role)}">Approve</button>` : ''}
          ${d.status === 'active' && people.length ? `<select data-person-select="${esc(d.device_id)}"><option value="">Choose profile…</option>${personOptions}</select><button class="btn" data-bind-person="${esc(d.device_id)}">Bind profile</button>` : ''}
          ${d.status === 'active' && d.person_id ? `<button class="btn" data-clear-person="${esc(d.device_id)}">Unbind profile</button>` : ''}
          ${d.status !== 'revoked' ? `<button class="btn" data-revoke="${esc(d.device_id)}">Revoke</button>` : ''}
        </div></div>
      </div>`).join('') : '<div class="notice">No devices enrolled yet.</div>';

    document.querySelectorAll('[data-approve]').forEach(btn => btn.onclick = async () => {
      btn.disabled = true;
      try {
        await post(`/api/connector-admin/devices/${encodeURIComponent(btn.dataset.approve)}/approve`, {role: btn.dataset.role || 'viewer'});
        setMessage('Device approved. It may now authenticate with its private key.', 'good');
        await refresh(true);
      } catch (error) { setMessage(`Approval failed: ${error.message}`, 'bad'); }
      finally { btn.disabled = false; }
    });
    document.querySelectorAll('[data-bind-person]').forEach(btn => btn.onclick = async () => {
      const select = document.querySelector(`[data-person-select="${CSS.escape(btn.dataset.bindPerson)}"]`);
      const personId = select?.value || '';
      if (!personId) return setMessage('Choose a Human Identity profile before binding the device.', 'warn');
      btn.disabled = true;
      try {
        await post(`/api/connector-admin/devices/${encodeURIComponent(btn.dataset.bindPerson)}/bind-person`, {person_id:personId});
        setMessage('Device bound to the selected Human Identity profile. New and existing authenticated sessions now carry that person identity.', 'good');
        await refresh(true);
      } catch (error) { setMessage(`Profile binding failed: ${error.message}`, 'bad'); }
      finally { btn.disabled = false; }
    });
    document.querySelectorAll('[data-clear-person]').forEach(btn => btn.onclick = async () => {
      if (!confirm('Remove the Human Identity profile binding from this device?')) return;
      btn.disabled = true;
      try {
        await post(`/api/connector-admin/devices/${encodeURIComponent(btn.dataset.clearPerson)}/clear-person`, {});
        setMessage('Device profile binding cleared.', 'good');
        await refresh(true);
      } catch (error) { setMessage(`Profile unbind failed: ${error.message}`, 'bad'); }
      finally { btn.disabled = false; }
    });
    document.querySelectorAll('[data-revoke]').forEach(btn => btn.onclick = async () => {
      if (!confirm('Revoke this device and all of its active Connector sessions?')) return;
      btn.disabled = true;
      try {
        await post(`/api/connector-admin/devices/${encodeURIComponent(btn.dataset.revoke)}/revoke`, {});
        setMessage('Device revoked and active sessions invalidated.', 'good');
        await refresh(true);
      } catch (error) { setMessage(`Revocation failed: ${error.message}`, 'bad'); }
      finally { btn.disabled = false; }
    });
  }

  function renderAudit() {
    const rows = (state?.audit || []).slice(0, 60);
    $('audit').innerHTML = rows.length ? rows.map(x => `<div class="audit-row"><strong>${esc(x.event_type)}</strong><span>${esc(x.result)} · ${esc(x.device_id || 'system')} · ${esc(stamp(x.created_at))}</span><small>${esc(JSON.stringify(x.detail || {}))}</small></div>`).join('') : '<div class="notice">No Connector audit events yet.</div>';
  }

  function render() {
    const s = state?.summary || {};
    setMetric('m-devices', s.devices ?? 0);
    setMetric('m-active', s.active_devices ?? 0, (s.active_devices || 0) ? 'ok' : '');
    setMetric('m-pending', s.pending_devices ?? 0, (s.pending_devices || 0) ? 'warn' : '');
    setMetric('m-sessions', s.active_sessions ?? 0);
    setMetric('m-notifications', s.notifications ?? 0);
    renderDevices(); renderAudit();
  }

  async function refresh(quiet=false) {
    try {
      if (!quiet) setMessage('Refreshing Secure Connector…');
      const [connector, identity] = await Promise.all([
        req('/api/connector-admin/state'),
        req('/api/identity/state')
      ]);
      state = connector;
      identityState = identity;
      render();
      setStatus('ONLINE', 'good');
      if (!quiet) setMessage(`Connector online · ${state.summary?.active_devices || 0} active device(s) · ${state.summary?.active_sessions || 0} active session(s).`, 'good');
    } catch (error) {
      setStatus('OFFLINE', 'bad');
      setMessage(`Secure Connector unavailable: ${error.message}`, 'bad');
    }
  }

  $('issue-token').onclick = async () => {
    const btn = $('issue-token'); btn.disabled = true;
    try {
      const result = await post('/api/connector-admin/enrollments', {label:$('enroll-label').value.trim() || 'New MSC device', requested_role:$('enroll-role').value});
      $('issued-token').innerHTML = `<div class="section"><div class="label">One-time enrollment token</div><div class="token">${esc(result.enrollment_token)}</div><div class="notice warn">Expires ${esc(stamp(result.expires_at))}. Transfer it to the device once; MSC stores only its hash.</div></div>`;
      setMessage('Enrollment token issued. The device must still request enrollment and be approved.', 'good');
      await refresh(true);
    } catch (error) { setMessage(`Enrollment token failed: ${error.message}`, 'bad'); }
    finally { btn.disabled = false; }
  };

  $('send-notice').onclick = async () => {
    const title = $('notice-title').value.trim();
    if (!title) return setMessage('Notification title is required.', 'warn');
    const btn = $('send-notice'); btn.disabled = true;
    try {
      await post('/api/connector-admin/notifications', {event_type:'owner.manual', title, body:$('notice-body').value.trim(), severity:$('notice-severity').value, target_role:$('notice-role').value || null});
      $('notice-title').value=''; $('notice-body').value='';
      setMessage('Notification queued in the Connector relay.', 'good');
      await refresh(true);
    } catch (error) { setMessage(`Notification failed: ${error.message}`, 'bad'); }
    finally { btn.disabled = false; }
  };

  $('refresh').onclick = () => refresh();
  refresh();
  setInterval(() => refresh(true), 12000);
})();
