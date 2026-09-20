(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  async function load() {
    const box = $('data-readiness');
    if (!box) return;
    try {
      const response = await fetch('/api/runtime/data-readiness', {cache:'no-store'});
      const state = await response.json();
      if (!response.ok) throw new Error(state.error || ('HTTP ' + response.status));
      const c = state.counts || {};
      $('data-mode').textContent = state.fresh_install_likely ? 'FRESH / EMPTY' : 'POPULATED';
      $('data-mode').className = 'value ' + (state.fresh_install_likely ? 'warn' : 'ok');
      $('data-people').textContent = c.identity_people ?? 0;
      $('data-memory').textContent = c.memory_active ?? 0;
      $('data-world').textContent = c.world_entities ?? 0;
      $('data-artifacts').textContent = c.ingest_artifacts ?? 0;
      $('data-medical').textContent = c.medical_events ?? 0;
      $('data-reasons').innerHTML = (state.reasons || []).map(x => '<div class="item"><strong>Diagnostic</strong><span>' + esc(x) + '</span></div>').join('') || '<div class="item"><strong>Data state</strong><span>No readiness warnings.</span></div>';
      const person = document.getElementById('node-people');
      if (person && Number(c.identity_people || 0) === 0) {
        person.dataset.state = 'blocked';
        const status = person.querySelector('[data-role="state"]');
        const detail = person.querySelector('[data-role="detail"]');
        if (status) status.textContent = 'EMPTY';
        if (detail) detail.textContent = 'Human Identity store is live but currently empty';
      }
    } catch (error) {
      $('data-mode').textContent = 'UNKNOWN';
      $('data-reasons').innerHTML = '<div class="item"><strong>Readiness unavailable</strong><span>' + esc(error.message) + '</span></div>';
    }
  }
  load();
})();