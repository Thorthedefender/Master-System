(() => {
  const API = '/api/ingest';
  const FIXTURE = '/fixtures/msc-ingest-control-center-v1.json';
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const state = {
    mode: 'fixture', summary: {}, limits: {}, preflight: null, jobs: [], events: [], adapters: [], ready: [], deliveries: [],
    reviewQueue: [], identityPeople: [], reviewSelected: new Set(), reviewPage: 0, reviewPageSize: 24,
    selectedJob: null, selectedArtifact: null
  };

  function setStatus(text) { $('status').textContent = text; }
  function setMode(mode) {
    state.mode = mode;
    $('mode-label').textContent = mode === 'live' ? 'live ingest API' : 'fixture / offline';
    $('mode-dot').classList.toggle('live', mode === 'live');
    const preflightReady=Boolean(state.preflight?.summary?.sources)&&state.preflight?.accepted===true&&
      (state.preflight?.sources||[]).every(item=>item.source?.settled===true);
    $('scan').disabled = mode !== 'live' || !preflightReady;
  }

  async function request(url, options = {}) {
    const response = await fetch(url, {cache:'no-store', ...options});
    let payload = {};
    try { payload = await response.json(); } catch (_) { payload = {}; }
    if (!response.ok) {
      const error = new Error(payload.detail || payload.error || `${response.status} ${response.statusText}`);
      error.payload = payload;
      throw error;
    }
    return payload;
  }

  async function post(url, body = {}) {
    return request(url, {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify(body)
    });
  }

  const fallbackAdapters = () => [
    ['person-store','Person Store','MSC_INGEST_PERSON_STORE_URL'],
    ['growth-engine','Growth Engine','MSC_INGEST_GROWTH_URL'],
    ['knowledge-fabric','Knowledge Fabric','MSC_INGEST_KNOWLEDGE_URL'],
    ['calibration-candidate-registry','Calibration Candidate Registry','MSC_INGEST_CALIBRATION_CANDIDATE_URL'],
    ['project-artifact-archive','Project Artifact Archive','MSC_INGEST_ARCHIVE_URL']
  ].map(([adapter_id,title,env_var]) => ({adapter_id,title,env_var,configured:false,endpoint:null}));

  function fixtureAdapter(artifact) {
    if (!artifact) return null;
    const route = String(artifact.effective_route || artifact.proposed_route || '').toLowerCase();
    const domain = String(artifact.domain || '').toLowerCase();
    let id = null;
    if (domain === 'calibration') id = 'calibration-candidate-registry';
    else if (route.startsWith('growth/') || domain === 'growth') id = 'growth-engine';
    else if (route.startsWith('knowledge/') || route.startsWith('timeline/') || ['knowledge','timeline'].includes(domain)) id = 'knowledge-fabric';
    else if (route.startsWith('person/') || route.startsWith('people/') || domain === 'person') id = 'person-store';
    else if (route.startsWith('archive/') || route.startsWith('project/')) id = 'project-artifact-archive';
    return state.adapters.find(a => a.adapter_id === id) || null;
  }

  function fixturePromotion(artifact) {
    if (!artifact || artifact.status !== 'APPROVED') return null;
    const adapter = fixtureAdapter(artifact);
    return {
      schema:'MSC-INGEST-PROMOTION-ENVELOPE-1.0', mode:'HANDOFF_ONLY',
      job_id: state.selectedJob?.id, artifact_id: artifact.id,
      source:{name:state.selectedJob?.source_name,sha256:state.selectedJob?.source_sha256,project:state.selectedJob?.source_project},
      artifact:{relative_path:artifact.relative_path,sha256:artifact.sha256,size_bytes:artifact.size_bytes || 0,staged_path:artifact.staged_path || '/data/staged/fixture',domain:artifact.domain,artifact_type:artifact.artifact_type,classification_person_ref:artifact.person_ref,classification_route:artifact.proposed_route,confidence:artifact.confidence},
      approval:{decision_id:artifact.latest_decision?.decision_id || 'fixture-decision',actor:'fixture',approved_at:artifact.updated_at || 'fixture',effective_route:artifact.effective_route || artifact.proposed_route,effective_person_ref:artifact.effective_person_ref ?? artifact.person_ref},
      authoritative_write_performed:false,
      adapter: adapter ? {adapter_id:adapter.adapter_id,title:adapter.title,configured:false} : {adapter_id:null,title:'No safe adapter',configured:false}
    };
  }

  async function loadLive() {
    const [summary, jobs, adapters, ready, deliveries, reviewQueue, identity] = await Promise.all([
      request(`${API}/summary`),
      request(`${API}/jobs?limit=500`),
      request(`${API}/adapters`),
      request(`${API}/ready?limit=500`),
      request(`${API}/deliveries?limit=500`),
      request(`${API}/review-queue?limit=1000&modality=image`),
      request('/api/identity/state').catch(() => ({people:[]}))
    ]);
    state.summary = summary.queue || {};
    state.limits = summary.limits || {};
    state.jobs = jobs.jobs || [];
    state.adapters = adapters.adapters || [];
    state.ready = ready.envelopes || [];
    state.deliveries = deliveries.deliveries || [];
    state.reviewQueue = reviewQueue.artifacts || [];
    state.identityPeople = identity.people || [];
    const liveIds = new Set(state.reviewQueue.map(x => x.id));
    state.reviewSelected = new Set([...state.reviewSelected].filter(id => liveIds.has(id)));
    const maxPage = Math.max(0, Math.ceil(state.reviewQueue.length / state.reviewPageSize) - 1);
    state.reviewPage = Math.min(state.reviewPage, maxPage);
    state.events = [];
    setMode('live');
    setStatus('Live: review, previews, bulk person assignment, handoff, and node drill-down APIs connected.');
  }

  async function loadFixture() {
    const fixture = await request(FIXTURE);
    state.summary = fixture.summary || {};
    state.limits = fixture.limits || {};
    state.jobs = fixture.jobs || [];
    state.events = fixture.events || [];
    state.adapters = fixture.adapters || fallbackAdapters();
    state.deliveries = fixture.deliveries || [];
    state.ready = fixture.ready || [];
    state.reviewQueue = [];
    state.identityPeople = [];
    state.reviewSelected.clear();
    setMode('fixture');
    setStatus('Fixture mode: review changes stay in this browser; dispatch is disabled.');
  }

  async function refresh() {
    const priorJob = state.selectedJob?.id;
    const priorArtifact = state.selectedArtifact?.id;
    try { await loadLive(); }
    catch (_) { await loadFixture(); }
    state.selectedJob = null;
    state.selectedArtifact = null;
    renderAll();
    if (priorJob && state.jobs.some(j => j.id === priorJob)) await selectJob(priorJob, priorArtifact);
  }

  function n(...keys) {
    for (const key of keys) if (state.summary[key] !== undefined) return Number(state.summary[key]) || 0;
    return 0;
  }

  function fmtBytes(value) {
    const n=Number(value||0);
    if(!Number.isFinite(n)||n<0)return '—';
    const units=['B','KiB','MiB','GiB','TiB'];let x=n,i=0;
    while(x>=1024&&i<units.length-1){x/=1024;i++}
    return `${x.toFixed(i===0?0:x>=100?0:x>=10?1:2)} ${units[i]}`;
  }

  function renderPreflight() {
    const auto=Boolean(state.limits?.auto_scan);
    $('autoscan-state').textContent=auto?'AUTO-SCAN ON':'AUTO-SCAN OFF · OWNER TRIGGERED';
    $('autoscan-state').className=`badge ${auto?'warn':'good'}`;
    const data=state.preflight;
    if(!data){
      const l=state.limits||{};
      $('preflight-summary').innerHTML=state.mode==='live'
        ? `Ready for preflight · per-file ${fmtBytes(l.max_file_bytes)} · archive ${l.max_archive_members??'—'} members / ${fmtBytes(l.max_unpacked_bytes)} unpacked · storage margin ×${l.preflight_storage_margin??'—'}.`
        : 'Preflight requires the live ingest API.';
      $('preflight-list').innerHTML='';
      return;
    }
    const s=data.summary||{};
    $('preflight-summary').innerHTML=`<b class="${s.blocked?'bad':'good'}">${s.sources||0} source(s) · ${s.accepted||0} ready · ${s.blocked||0} blocked</b> · ${s.warnings||0} warning(s). No staging or DB writes were performed.`;
    $('preflight-list').innerHTML=(data.sources||[]).length?(data.sources||[]).map(item=>{
      const src=item.source||{},arc=item.archive||{},storage=item.storage||{};
      const blockers=(item.blockers||[]).map(x=>`<small class="bad">BLOCKER · ${esc(x)}</small>`).join('');
      const warnings=(item.warnings||[]).map(x=>`<small class="warn">WARN · ${esc(x)}</small>`).join('');
      const archive=src.container==='zip'
        ? `<span>ZIP · ${arc.member_count??0} members · ${fmtBytes(arc.total_unpacked_bytes)} unpacked · largest ${fmtBytes(arc.largest_member_bytes)} · ratio ${arc.compression_ratio??'—'}×</span>`
        : `<span>single file · ${fmtBytes(src.size_bytes)}</span>`;
      const mods=Object.entries(item.modality_counts||{}).map(([k,v])=>`${k}=${v}`).join(' · ')||'no modality count';
      const ready=item.accepted&&src.settled===true;
      const decrypt=item.decryption||{};
      const decryptControls=decrypt.required
        ? decrypt.secret_loaded
          ? `<div class="notice good">Encrypted ZIP · temporary decryption secret loaded · secret is memory-only and will be forgotten after processing or expiry.<div class="actions"><button class="btn" data-clear-decrypt="${esc(src.name)}">Forget temporary secret</button></div></div>`
          : `<div class="notice warn">Encrypted ZIP · enter its passphrase to authorize this source only. MSC does not persist the passphrase.<div class="actions"><input type="password" autocomplete="off" data-decrypt-pass="${esc(src.name)}" placeholder="Temporary archive passphrase"><button class="btn primary" data-load-decrypt="${esc(src.name)}">Load temporary secret</button></div></div>`
        : '';
      const manifestState=item.manifest?.present?(item.manifest?.parseable===true?'present + valid':item.manifest?.parseable===false?'present + invalid':'present · locked until decryption'):'not found';
      return `<div class="preflight-source ${ready?'ready':'blocked'}"><strong>${esc(src.name)}</strong>${archive}<span>${esc(mods)} · storage need ${fmtBytes(storage.estimated_required_with_margin_bytes)} / free ${fmtBytes(storage.data_free_bytes)}</span><small>manifest ${manifestState} · settled ${src.settled?'yes':'no'} · <b class="${ready?'good':'bad'}">${ready?'READY TO SCAN':item.accepted?'WAITING TO SETTLE':'BLOCKED'}</b></small>${blockers}${warnings}${decryptControls}${ready?'<div class="actions"><button class="btn primary" data-scan-source="'+esc(src.name)+'">Scan this source</button></div>':''}</div>`;
    }).join(''):'<div class="notice">No eligible top-level files are currently in the watched drop directory.</div>';
    document.querySelectorAll('[data-scan-source]').forEach(b=>b.onclick=()=>startAsyncScan(b.dataset.scanSource));
    document.querySelectorAll('[data-load-decrypt]').forEach(b=>b.onclick=()=>loadDecryptSecret(b.dataset.loadDecrypt));
    document.querySelectorAll('[data-clear-decrypt]').forEach(b=>b.onclick=()=>clearDecryptSecret(b.dataset.clearDecrypt));
    setMode(state.mode);
  }

  async function loadDecryptSecret(source){
    if(state.mode!=='live')return;
    const input=document.querySelector(`[data-decrypt-pass="${CSS.escape(source)}"]`);
    const passphrase=input?.value||'';
    if(input)input.value='';
    if(!passphrase){setStatus('Enter the archive passphrase first.');return}
    setStatus(`Loading temporary decryption secret for ${source}…`);
    try{
      await post(`${API}/decryption/secret`,{source,passphrase});
      await preflightDrop();
      setStatus(`Temporary decryption secret loaded for ${source}. It will be forgotten after processing or expiry.`);
    }catch(e){setStatus(`Decryption secret rejected: ${e.message}`)}
  }

  async function clearDecryptSecret(source){
    if(state.mode!=='live')return;
    try{
      await post(`${API}/decryption/clear`,{source});
      await preflightDrop();
      setStatus(`Temporary decryption secret forgotten for ${source}.`);
    }catch(e){setStatus(`Unable to clear decryption secret: ${e.message}`)}
  }

  async function preflightDrop() {
    if(state.mode!=='live'){setStatus('Preflight requires the live ingest API.');return}
    $('preflight-summary').textContent='Inspecting drop sources without staging…';
    try{
      state.preflight=await request(`${API}/preflight`);
      renderPreflight();
      setStatus(state.preflight.accepted?'Preflight passed. Review the report, then Scan drop when ready.':'Preflight found blockers. Nothing was staged.');
    }catch(e){
      state.preflight=null;renderPreflight();setStatus(`Preflight failed: ${e.message}`);
    }
  }

  function reviewPageRows() {
    const start = state.reviewPage * state.reviewPageSize;
    return state.reviewQueue.slice(start, start + state.reviewPageSize);
  }

  function renderReviewWorkbench() {
    const root = $('review-grid');
    if (!root) return;
    const rows = reviewPageRows();
    const total = state.reviewQueue.length;
    const selected = state.reviewSelected.size;
    const pageCount = Math.max(1, Math.ceil(total / state.reviewPageSize));
    $('review-workbench-count').textContent = `${total} IMAGE${total===1?'':'S'} NEED REVIEW`;
    $('review-page-label').textContent = total ? `Page ${state.reviewPage + 1} of ${pageCount} · ${selected} selected` : 'No image review items';
    $('review-prev').disabled = state.reviewPage <= 0;
    $('review-next').disabled = state.reviewPage >= pageCount - 1 || total === 0;

    const personSelect = $('review-person');
    const previous = personSelect.value;
    personSelect.innerHTML = '<option value="">Choose a known person…</option>' + state.identityPeople.map(person =>
      `<option value="${esc(person.person_id)}">${esc(person.display_name || person.person_id)} · ${esc(person.person_id)}</option>`
    ).join('');
    if (state.identityPeople.some(person => person.person_id === previous)) personSelect.value = previous;

    const hasPerson = Boolean(personSelect.value);
    $('review-assign').disabled = state.mode !== 'live' || !selected || !hasPerson;
    $('review-approve').disabled = state.mode !== 'live' || !selected || !hasPerson;
    $('review-archive').disabled = state.mode !== 'live' || !selected;
    $('review-reject').disabled = state.mode !== 'live' || !selected;
    $('review-select-page').disabled = !rows.length;
    $('review-clear').disabled = !selected;

    if (!state.identityPeople.length) {
      $('review-workbench-status').innerHTML = '<span class="warn">No authoritative people exist yet.</span> Create a person in <b>People</b>, then return here. The  staged files stay untouched.';
    } else if (!total) {
      $('review-workbench-status').innerHTML = '<span class="good">No staged images currently require review.</span>';
    } else {
      $('review-workbench-status').innerHTML = `${total} staged image${total===1?'':'s'} are actionable. Preview them, select related items, then choose a known person. No visual identity is inferred automatically.`;
    }

    root.innerHTML = rows.map(a => {
      const checked = state.reviewSelected.has(a.id);
      const effective = a.effective_person_ref || a.person_ref || 'unassigned';
      const source = a.source_project || a.source_name || a.job_id;
      return `<label class="review-card${checked?' selected':''}" data-review-card="${esc(a.id)}">
        <input type="checkbox" data-review-check="${esc(a.id)}" ${checked?'checked':''}>
        <img loading="lazy" alt="Preview of ${esc(a.relative_path)}" src="${API}/artifacts/${encodeURIComponent(a.id)}/preview?max=480">
        <div class="review-meta"><strong>${esc(a.relative_path)}</strong><span>${esc(source)}</span><small>person ${esc(effective)} · ${esc(a.disposition)}</small></div>
      </label>`;
    }).join('');

    root.querySelectorAll('[data-review-check]').forEach(input => {
      input.addEventListener('change', () => {
        const id = input.dataset.reviewCheck;
        if (input.checked) state.reviewSelected.add(id); else state.reviewSelected.delete(id);
        renderReviewWorkbench();
      });
    });
    root.querySelectorAll('img').forEach(img => {
      img.addEventListener('error', () => {
        const replacement = document.createElement('div');
        replacement.className = 'preview-failed';
        replacement.textContent = 'Preview unavailable';
        img.replaceWith(replacement);
      }, {once:true});
    });
  }

  async function batchReview(action) {
    if (state.mode !== 'live') return;
    const person = $('review-person').value;
    const ids = [...state.reviewSelected];
    if (!ids.length) { setStatus('Select one or more staged images first.'); return; }
    if (!['reject','archive'].includes(action) && !person) { setStatus('Choose the known person for the selected images first.'); return; }

    const label = action === 'approve' ? 'Assigning + approving' : (action === 'archive' ? 'Approving as shared/archive' : (action === 'reject' ? 'Rejecting' : 'Assigning'));
    setStatus(`${label} ${ids.length} image${ids.length===1?'':'s'}…`);
    $('review-assign').disabled = true;
    $('review-approve').disabled = true;
    try {
      const result = await post(`${API}/review/batch`, {
        action,
        artifact_ids: ids,
        person_ref: ['reject','archive'].includes(action) ? null : person,
        actor: 'control-center',
        note: action === 'approve' ? 'visual review batch assignment + approval' : (action === 'archive' ? 'visual review batch shared/archive approval' : (action === 'reject' ? 'visual review batch rejection' : 'visual review batch assignment'))
      });
      state.reviewSelected.clear();
      await refresh();
      const failed = Number(result.failed || 0);
      setStatus(failed
        ? `Batch finished with ${result.succeeded || 0} succeeded and ${failed} failed. Review the remaining queue.`
        : `Batch complete · ${result.succeeded || ids.length} ${action === 'approve' ? 'assigned + approved' : (action === 'archive' ? 'approved as shared/archive' : (action === 'reject' ? 'rejected' : 'assigned'))}.`);
    } catch (error) {
      setStatus(`Batch review failed: ${error.message}`);
      renderReviewWorkbench();
    }
  }

  function renderCounts() {
    $('jobs-total').textContent = n('jobs_total');
    $('review-total').textContent = n('artifacts_review_required');
    const ready = state.ready.length || n('artifacts_approved_for_downstream_import');
    $('ready-total').textContent = ready;
    $('delivered-total').textContent = state.deliveries.filter(d => d.status === 'DELIVERED').length;
  }

  function renderAdapters() {
    const root = $('adapters');
    if (!state.adapters.length) { root.innerHTML = '<div class="notice">No adapter registry loaded.</div>'; return; }
    root.innerHTML = state.adapters.map(a => `
      <a class="adapter" href="/master/node?node=adapter&adapter=${encodeURIComponent(a.adapter_id)}">
        <strong>${esc(a.title || a.adapter_id)}</strong>
        <span class="${a.configured?'good':'warn'}">${a.configured?'CONFIGURED':'BLOCKED · NOT CONFIGURED'}</span>
        <span>${esc(a.adapter_id)}</span>
        <span class="mono">${esc(a.endpoint || a.env_var || '')}</span>
      </a>`).join('');
  }

  function dispositionClass(value) {
    const x = String(value || '');
    if (x.includes('APPROVED') || x === 'AUTO_STAGE' || x === 'DELIVERED') return 'good';
    if (x === 'QUARANTINE' || x === 'REJECTED' || x === 'FAILED') return 'bad';
    return 'warn';
  }

  function renderQueue() {
    const root = $('queue'); root.innerHTML = '';
    if (!state.jobs.length) { root.innerHTML = '<div class="notice">No ingest jobs.</div>'; return; }
    for (const job of state.jobs) {
      const row = document.createElement('button');
      row.className = `queue-row${state.selectedJob?.id===job.id?' active':''}`;
      const count = job.artifact_count ?? job.artifacts?.length ?? job.summary?.artifact_count ?? 0;
      row.innerHTML = `<span><strong>${esc(job.source_name)}</strong><small>${esc(count)} artifact(s) · ${esc(job.status)}</small></span><span class="project"><small>${esc(job.source_project || 'unknown project')}</small></span><span class="badge ${dispositionClass(job.disposition)}">${esc(job.disposition)}</span>`;
      row.onclick = () => selectJob(job.id);
      root.appendChild(row);
    }
  }

  async function selectJob(jobId, artifactId = null) {
    let job = state.jobs.find(j => j.id === jobId); if (!job) return;
    if (state.mode === 'live') {
      try { job = (await request(`${API}/jobs/${encodeURIComponent(jobId)}`)).job || job; }
      catch (e) { setStatus(`Job detail failed: ${e.message}`); }
    }
    state.selectedJob = job; state.selectedArtifact = null;
    renderQueue(); renderJob();
    await loadEvents(jobId);
    if (artifactId && job.artifacts?.some(a => a.id === artifactId)) await selectArtifact(artifactId);
    else if (job.artifacts?.length) await selectArtifact(job.artifacts[0].id);
  }

  function renderJob() {
    const job = state.selectedJob;
    $('job-title').textContent = job?.source_name || 'Nothing selected';
    $('open-job-node').hidden = !job;
    $('open-job-node').href = job ? `/master/node?node=job&id=${encodeURIComponent(job.id)}` : '/master/node?node=ingest';
    $('job-inspector').innerHTML = job ? [
      ['Project',job.source_project || '—'],['Job ID',job.id],['Status',job.status],['Disposition',job.disposition],['Source SHA-256',`<span class="mono">${esc(job.source_sha256 || '')}</span>`]
    ].map(([k,v])=>`<dt>${esc(k)}</dt><dd>${v}</dd>`).join('') : '';
    const root = $('artifacts'); root.innerHTML='';
    for (const a of job?.artifacts || []) {
      const row=document.createElement('button'); row.className=`artifact-row${state.selectedArtifact?.id===a.id?' active':''}`;
      const modality=a.metadata?.multimodal?.modality;
      row.innerHTML=`<strong>${esc(a.relative_path)}</strong><small>${esc(a.domain)}${modality?' · '+esc(modality):''} · ${esc(a.person_ref || 'unassigned')} · ${esc(a.status)} / ${esc(a.disposition)}</small>`;
      row.onclick=()=>selectArtifact(a.id); root.appendChild(row);
    }
  }

  async function selectArtifact(id) {
    let a = state.selectedJob?.artifacts?.find(x => x.id === id); if (!a) return;
    if (state.mode === 'live') {
      try { a = (await request(`${API}/artifacts/${encodeURIComponent(id)}`)).artifact || a; }
      catch (e) { setStatus(`Artifact detail failed: ${e.message}`); }
    }
    state.selectedArtifact = a; renderJob(); renderArtifact(); renderHandoff(); renderDeliveries();
  }

  function renderArtifact() {
    const a=state.selectedArtifact;
    $('artifact-title').textContent=a?.relative_path || 'Select an artifact';
    $('open-artifact-node').hidden = !a;
    $('open-artifact-node').href = a ? `/master/node?node=artifact&id=${encodeURIComponent(a.id)}` : '/master/node?node=ingest';
    if(a){
      const mm=a.metadata?.multimodal||{};
      const extraction=mm.extraction||{};
      const layers=mm.layers||{};
      const features=(extraction.planned_features||[]).join(' · ') || '—';
      const layerText=Object.entries(layers).map(([k,v])=>`${k.replaceAll('_',' ')}=${v}`).join(' · ') || '—';
      $('artifact-inspector').innerHTML = [
        ['Type',esc(a.artifact_type)],['Domain',esc(a.domain)],['Modality',esc(mm.modality||'unknown')],
        ['Media type',esc(mm.media_type||a.media_type||'—')],
        ['Extraction',`<span class="${extraction.model_required?'warn':'good'}">${esc(extraction.status||'not profiled')}</span>`],
        ['Model required',extraction.model_required===true?'yes — semantic extraction pending':extraction.model_required===false?'no':'—'],
        ['Planned features',esc(features)],['Data layers',esc(layerText)],
        ['Person',esc(a.effective_person_ref ?? a.person_ref ?? 'unassigned')],['Confidence',esc(a.confidence)],
        ['Status',esc(a.status)],['Disposition',esc(a.disposition)],
        ['Proposed route',`<span class="mono">${esc(a.proposed_route)}</span>`],
        ['Effective route',`<span class="mono">${esc(a.effective_route || a.proposed_route)}</span>`],
        ['Reason',esc(a.reason)],['SHA-256',`<span class="mono">${esc(a.sha256)}</span>`]
      ].map(([k,v])=>`<dt>${esc(k)}</dt><dd>${v ?? '—'}</dd>`).join('');
    } else {
      $('artifact-inspector').innerHTML='';
    }
    const terminal = !a || a.status === 'REJECTED';
    $('approve').disabled = terminal || a.status === 'APPROVED';
    $('reroute').disabled = terminal || a.status === 'APPROVED';
    $('reject').disabled = terminal;
  }

  function currentPromotion() {
    const id=state.selectedArtifact?.id; if (!id) return null;
    return state.ready.find(x=>x.artifact_id===id) || (state.mode==='fixture' ? fixturePromotion(state.selectedArtifact) : null);
  }

  function renderHandoff() {
    const promotion=currentPromotion();
    const box=$('handoff-state'), inspector=$('handoff-inspector');
    if (!promotion) {
      box.className='notice'; box.textContent='Artifact is not approved for downstream handoff.'; inspector.innerHTML='';
      $('validate').disabled=true; $('dispatch').disabled=true; return;
    }
    const a=promotion.adapter || {}; const configured=Boolean(a.configured);
    box.className=`notice ${configured?'good':'warn'}`;
    box.textContent = configured ? 'Approved and adapter configured. Validate before dispatch.' : 'Approved, but destination adapter is not configured.';
    inspector.innerHTML=[['Adapter',a.title || a.adapter_id || 'No safe adapter'],['Adapter ID',a.adapter_id],['Configured',configured],['Decision',promotion.approval?.decision_id],['Effective person',promotion.approval?.effective_person_ref],['Effective route',`<span class="mono">${esc(promotion.approval?.effective_route)}</span>`]].map(([k,v])=>`<dt>${esc(k)}</dt><dd>${v ?? '—'}</dd>`).join('');
    $('validate').disabled = state.mode!=='live';
    $('dispatch').disabled = state.mode!=='live' || !configured;
  }

  function renderDeliveries() {
    const id=state.selectedArtifact?.id;
    const rows=state.deliveries.filter(d=>!id || d.artifact_id===id);
    $('deliveries').innerHTML = rows.length ? rows.map(d=>{
      const inner=`<strong class="${dispositionClass(d.status)}">${esc(d.status)} · ${esc(d.adapter_id || 'no adapter')}</strong><span>${esc(d.created_at || '')}${d.receipt_id?` · receipt=${esc(d.receipt_id)}`:''}</span>${d.error?`<small class="bad">${esc(d.error)}</small>`:''}`;
      return d.receipt_id ? `<a class="item node-link" href="/master/node?node=receipt&id=${encodeURIComponent(d.receipt_id)}">${inner}</a>` : `<div class="item">${inner}</div>`;
    }).join('') : '<div class="notice">No delivery attempts for this selection.</div>';
  }

  async function loadEvents(jobId) {
    if (state.mode==='live') {
      try { state.events=(await request(`${API}/events?job_id=${encodeURIComponent(jobId)}`)).events || []; }
      catch (_) { state.events=[]; }
    }
    renderAudit();
  }

  function renderAudit() {
    const rows=state.events.filter(e=>!state.selectedJob || e.job_id===state.selectedJob.id);
    $('audit').innerHTML=rows.length?rows.map(e=>`<div class="item"><strong>${esc(e.event_type)}</strong><span>${esc(e.created_at || '')} · ${esc(e.artifact_id || e.job_id || '')}</span></div>`).join(''):'<div class="notice">No audit events loaded.</div>';
  }

  function renderAll() { renderCounts(); renderPreflight(); renderReviewWorkbench(); renderAdapters(); renderQueue(); renderJob(); renderArtifact(); renderHandoff(); renderDeliveries(); renderAudit(); }

  async function pollScanTask(taskId) {
    try{
      const x=await request(`${API}/scan-tasks/${encodeURIComponent(taskId)}`);
      const task=x.task||{};
      if(task.status==='queued'||task.status==='running'){
        setStatus(`Mass ingest scan ${task.status} · ${task.source||'all preflighted sources'} · task ${taskId}`);
        setTimeout(()=>pollScanTask(taskId),2000);
        return;
      }
      const result=task.result||{};
      if(task.status==='completed'){
        setStatus(`Scan completed · ${result.processed?.length||0} processed · ${result.skipped?.length||0} skipped.`);
      }else{
        setStatus(`Scan failed · ${task.error||'see ingest audit'} · ${result.errors?.length||0} source error(s).`);
      }
      state.preflight=null;
      await refresh();
    }catch(e){setStatus(`Scan status check failed: ${e.message}. The ingest worker may still be running; Refresh to inspect jobs.`)}
  }

  async function startAsyncScan(sourceName=null) {
    if(state.mode!=='live'){setStatus('Scan requires the live ingest API.');return}
    if(sourceName===null){
      const ready=Boolean(state.preflight?.summary?.sources)&&state.preflight?.accepted===true&&
        (state.preflight?.sources||[]).every(item=>item.source?.settled===true);
      if(!ready){setStatus('Run Preflight drop first; all sources must be ready before an all-drop scan.');return}
    }
    setStatus(`Starting owner-triggered background scan · ${sourceName||'all preflighted sources'}…`);
    try{
      const x=await post(`${API}/scan`,{async:true,source:sourceName});
      const task=x.task;
      if(!task?.task_id)throw new Error('ingest did not return a scan task id');
      setStatus(`Scan accepted · task ${task.task_id}. Processing continues on the ingest node even if this page is refreshed.`);
      setTimeout(()=>pollScanTask(task.task_id),750);
    }catch(e){setStatus(`Scan not started: ${e.message}`)}
  }

  async function review(action) {
    const a=state.selectedArtifact; if (!a) return;
    if (state.mode==='fixture') {
      if (action==='reroute') {
        const route=prompt('Effective route',a.effective_route || a.proposed_route); if (!route) return;
        const person=prompt('Person ref (blank = unchanged)',a.effective_person_ref ?? a.person_ref ?? '') ?? '';
        a.effective_route=route; if(person.trim())a.effective_person_ref=person.trim(); a.disposition='REVIEW_REQUIRED'; a.status='STAGED';
      } else if (action==='approve') {
        a.status='APPROVED'; a.disposition='APPROVED_FOR_DOWNSTREAM_IMPORT'; a.latest_decision={decision_id:'fixture-'+Date.now(),action:'APPROVE',route:a.effective_route || a.proposed_route,person_ref:a.effective_person_ref ?? a.person_ref};
      } else { a.status='REJECTED'; a.disposition='REJECTED'; }
      renderAll(); setStatus(`Fixture simulation: ${action} applied locally only.`); return;
    }
    const body={actor:'control-center'};
    if (action==='reroute') {
      const route=prompt('Effective route',a.effective_route || a.proposed_route); if (!route) return;
      const person=prompt('Person ref (blank = unchanged)',a.effective_person_ref ?? a.person_ref ?? '');
      body.route=route; if(person!==null && person.trim())body.person_ref=person.trim();
    }
    try { await post(`${API}/artifacts/${encodeURIComponent(a.id)}/${action}`,body); setStatus(`${action} recorded.`); await refresh(); await selectJob(state.selectedJob?.id || a.job_id,a.id); }
    catch(e){setStatus(`${action} blocked: ${e.message}`);}
  }

  async function handoff(action) {
    const a=state.selectedArtifact; if(!a || state.mode!=='live')return;
    try {
      const result=await post(`${API}/promotions/${encodeURIComponent(a.id)}/${action}`,{});
      const receipt=result.delivery?.receipt_id;
      setStatus(action==='validate'?'Adapter validation passed.':`Delivered${receipt?` · receipt ${receipt} · open from the delivery ledger`:''}.`);
      const fresh=await request(`${API}/deliveries?limit=100`); state.deliveries=fresh.deliveries || []; renderCounts(); renderDeliveries(); renderHandoff(); await loadEvents(state.selectedJob?.id);
    } catch(e) {
      setStatus(`${action} blocked: ${e.message}`);
      try { const fresh=await request(`${API}/deliveries?limit=100`); state.deliveries=fresh.deliveries || []; renderDeliveries(); } catch(_) {}
    }
  }

  $('review-person').onchange=()=>renderReviewWorkbench();
  $('review-select-page').onclick=()=>{
    reviewPageRows().forEach(a=>state.reviewSelected.add(a.id));
    renderReviewWorkbench();
  };
  $('review-clear').onclick=()=>{state.reviewSelected.clear();renderReviewWorkbench();};
  $('review-prev').onclick=()=>{if(state.reviewPage>0){state.reviewPage--;renderReviewWorkbench();window.location.hash='review-workbench';}};
  $('review-next').onclick=()=>{const max=Math.max(0,Math.ceil(state.reviewQueue.length/state.reviewPageSize)-1);if(state.reviewPage<max){state.reviewPage++;renderReviewWorkbench();window.location.hash='review-workbench';}};
  $('review-assign').onclick=()=>batchReview('assign');
  $('review-approve').onclick=()=>batchReview('approve');
  $('review-archive').onclick=()=>batchReview('archive');
  $('review-reject').onclick=()=>batchReview('reject');

  $('refresh').onclick=()=>refresh();
  $('preflight').onclick=()=>preflightDrop();
  $('scan').onclick=()=>startAsyncScan(null);
  $('approve').onclick=()=>review('approve'); $('reroute').onclick=()=>review('reroute'); $('reject').onclick=()=>review('reject');
  $('validate').onclick=()=>handoff('validate'); $('dispatch').onclick=()=>handoff('dispatch');

  refresh();
})();
