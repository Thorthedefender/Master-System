(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let state = {people: [], summary: {}, selected: null, filter: 'all'};

  async function req(url) {
    const response = await fetch(url, {cache: 'no-store'});
    let payload = {};
    try { payload = await response.json(); } catch (_) {}
    if (!response.ok) throw new Error(payload.detail || payload.error || `${response.status} ${response.statusText}`);
    return payload;
  }

  function domainsText(domains) {
    const entries = Object.entries(domains || {}).sort((a, b) => b[1] - a[1]);
    return entries.length ? entries.map(([name, count]) => `${name} ${count}`).join(' · ') : 'no domains';
  }

  function routeTone(route) {
    if (route.status === 'REJECTED') return 'bad';
    if (route.needs_review || route.disposition === 'QUARANTINE') return 'warn';
    if (route.status === 'APPROVED') return 'good';
    return '';
  }

  function filteredPeople() {
    if (state.filter === 'review') return state.people.filter(x => x.review_required > 0);
    if (state.filter === 'unassigned') return state.people.filter(x => !x.person_ref);
    return state.people;
  }

  function renderMetrics() {
    $('known-count').textContent = state.summary.people_known ?? 0;
    $('artifact-count').textContent = state.summary.artifacts_total ?? 0;
    $('unassigned-count').textContent = state.summary.unassigned_artifacts ?? 0;
    $('review-count').textContent = state.summary.review_required ?? 0;
  }

  function renderPeople() {
    const root = $('people-grid');
    const people = filteredPeople();
    root.innerHTML = people.length ? people.map(person => {
      const key = person.person_ref || '__unassigned__';
      const active = state.selected && (state.selected.person_ref || '__unassigned__') === key;
      return `<button class="person-card${active ? ' active' : ''}${person.person_ref ? '' : ' unassigned'}" data-person="${esc(key)}"><span class="person-head"><strong>${esc(person.label)}</strong><b class="${person.review_required ? 'warn' : 'good'}">${person.review_required ? `${person.review_required} REVIEW` : 'CLEAR'}</b></span><span>${esc(domainsText(person.domains))}</span><small>${person.artifact_count} artifacts · ${person.job_count} source jobs · ${person.approved} approved</small></button>`;
    }).join('') : '<div class="notice">No people match this filter.</div>';

    root.querySelectorAll('[data-person]').forEach(button => button.addEventListener('click', () => {
      const key = button.dataset.person;
      state.selected = state.people.find(x => (x.person_ref || '__unassigned__') === key) || null;
      renderPeople();
      renderSelected();
    }));
  }

  function renderSelected() {
    const person = state.selected;
    $('copy-hint').disabled = !person?.person_ref;
    if (!person) {
      $('person-title').textContent = 'Select a person';
      $('person-summary').innerHTML = '';
      $('routes').innerHTML = '<div class="notice">Choose a person card to inspect routing metadata.</div>';
      return;
    }
    $('person-title').textContent = person.label;
    const domainCards = Object.entries(person.domains || {}).sort((a,b)=>b[1]-a[1]).map(([domain,count]) => `<div class="mini"><span>${esc(domain)}</span><strong>${count}</strong></div>`).join('');
    $('person-summary').innerHTML = `<div class="mini"><span>Artifacts</span><strong>${person.artifact_count}</strong></div><div class="mini"><span>Jobs</span><strong>${person.job_count}</strong></div><div class="mini"><span>Review</span><strong class="${person.review_required ? 'warn' : 'good'}">${person.review_required}</strong></div><div class="mini"><span>Approved</span><strong class="good">${person.approved}</strong></div>${domainCards}`;

    const routes = person.routes || [];
    $('routes').innerHTML = routes.length ? routes.map(route => `<div class="route-row"><div><strong>${esc(route.relative_path)}</strong><span>${esc(route.source_project || route.source_name || route.job_id)}</span></div><div><span class="mono">${esc(route.effective_route)}</span><small>${esc(route.domain)} · confidence ${esc(route.confidence)}</small></div><b class="${routeTone(route)}">${esc(route.needs_review ? 'REVIEW' : route.status)}</b></div>`).join('') : '<div class="notice">No staged routes for this person.</div>';
  }

  function setFilter(filter) {
    state.filter = filter;
    document.querySelectorAll('[data-filter]').forEach(button => button.classList.toggle('primary', button.dataset.filter === filter));
    const shown = filteredPeople();
    if (state.selected && !shown.includes(state.selected)) state.selected = shown[0] || null;
    renderPeople();
    renderSelected();
  }

  async function refresh() {
    $('status').textContent = 'Loading person routing inventory…';
    try {
      const payload = await req('/api/ingest/people?limit=5000');
      state.people = payload.people || [];
      state.summary = payload.summary || {};
      const priorKey = state.selected && (state.selected.person_ref || '__unassigned__');
      state.selected = state.people.find(x => (x.person_ref || '__unassigned__') === priorKey) || state.people[0] || null;
      renderMetrics();
      renderPeople();
      renderSelected();
      $('mode').textContent = 'LIVE · ROUTING METADATA';
      $('status').textContent = 'Live ingest routing metadata loaded. No person database was opened.';
    } catch (error) {
      $('mode').textContent = 'UNAVAILABLE';
      $('status').textContent = `Person routing inventory unavailable: ${error.message}`;
    }
  }

  async function copyHint() {
    const person = state.selected;
    if (!person?.person_ref) return;
    const hint = JSON.stringify({
      schema: 'MSC-INGEST-MANIFEST-1.0',
      person_ref: person.person_ref,
      defaults: {require_review: true}
    }, null, 2);
    try {
      await navigator.clipboard.writeText(hint);
      $('status').textContent = `Copied ingest manifest hint for ${person.person_ref}.`;
    } catch (_) {
      window.prompt('Copy ingest manifest hint', hint);
    }
  }

  document.querySelectorAll('[data-filter]').forEach(button => button.addEventListener('click', () => setFilter(button.dataset.filter)));
  $('refresh').addEventListener('click', refresh);
  $('copy-hint').addEventListener('click', copyHint);
  refresh();
})();
