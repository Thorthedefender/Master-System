(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const metrics = [
    ['data-people','identity_people'], ['data-memory','memory_active'],
    ['data-world','world_entities'], ['data-artifacts','ingest_artifacts'],
    ['data-medical','medical_events']
  ];
  function render(state) {
    const flag = state?.fresh_install_likely;
    $('data-mode').textContent = flag === true ? 'LIKELY FRESH' :
      flag === false ? 'NOT FLAGGED FRESH' : 'UNKNOWN';
    $('data-mode').className = 'value' + (flag === true ? ' warn' : '');
    for (const [id,key] of metrics) {
      const value = state?.counts?.[key];
      $(id).textContent = Number.isSafeInteger(value) && value >= 0 ? value : '—';
    }
    const reasons = state?.reasons;
    if (!Array.isArray(reasons) || reasons.some(x => typeof x !== 'string' || !x.trim())) {
      $('data-reasons').innerHTML = '<div class="item"><strong>Diagnostics unavailable</strong><span>Readiness warnings unknown.</span></div>';
    } else {
      $('data-reasons').innerHTML = reasons.map(x => '<div class="item"><strong>Diagnostic</strong><span>' +
        esc(x) + '</span></div>').join('') ||
        '<div class="item"><strong>Data state</strong><span>No readiness warnings reported.</span></div>';
    }
    // This independent data-count snapshot is not the authoritative
    // topology/health source. Never overwrite another widget's status.
  }
  async function load() {
    const box = $('data-readiness');
    if (!box) return;
    try {
      const response = await fetch('/api/runtime/data-readiness', {cache:'no-store'});
      const state = await response.json();
      if (!response.ok) throw new Error('Readiness unavailable');
      render(state);
    } catch (error) {
      render(null);
      $('data-reasons').innerHTML = '<div class="item"><strong>Readiness unavailable</strong><span>Counts and warnings unknown.</span></div>';
    }
  }
  load();
})();