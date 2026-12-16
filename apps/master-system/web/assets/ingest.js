(() => {
  const API = '/api/ingest';
  const FIXTURE = '/fixtures/msc-ingest-control-center-v1.json';
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const state = {
    mode: 'fixture', summary: {}, limits: {}, preflight: null, jobs: [], allJobs: [], workflow: null, workflowHistory: false, routingOptions: [], events: [], adapters: [], ready: [], deliveries: [], identityPeople: [],
    nativeSummary: {}, acceptance: null, selectedJob: null, selectedArtifact: null, nativeProjection: null, selectedAdapter: null
  };

  const linkedParams = new URLSearchParams(window.location.search);
  let pendingLink = linkedParams.get('job_id') ? {jobId:linkedParams.get('job_id'),artifactId:linkedParams.get('artifact_id')} : null;
  let selectionEpoch = 0;
  let scopedReview = null;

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
      adapter: adapter ? {adapter_id:adapter.adapter_id,title:adapter.title,configured:false} : {adapter_id:null,title:'No optional external adapter',configured:false}
    };
  }

  async function loadLive() {
    const [summary, jobs, workflow, workflowJobs, routing, adapters, ready, deliveries, identity, native, acceptance] = await Promise.all([
      request(`${API}/summary`),
      request(`${API}/jobs?limit=100`),
      request(`${API}/workflow?limit=100`),
      request(`${API}/workflow-jobs?limit=100`),
      request(`${API}/routing-options`),
      request(`${API}/adapters`),
      request(`${API}/ready?limit=100`),
      request(`${API}/deliveries?limit=100`),
      request('/api/identity/state').catch(() => ({people:[]})),
      request('/api/native-ingest/projections?limit=1').catch(() => ({summary:{}})),
      request('/api/native-ingest/acceptance').catch(() => null)
    ]);
    state.summary = summary.queue || {};
    state.limits = summary.limits || {};
    state.allJobs = jobs.jobs || [];
    state.workflow = workflow;
    state.workflowHistory = false;
    state.routingOptions = routing.destinations || [];
    const activeByJob = new Map();
    for(const job of workflowJobs.jobs || []){
      const id=String(job.id||'').trim(); if(!id)continue;
      activeByJob.set(id,job);
    }
    for(const job of state.allJobs){
      if(['PROCESSING','FAILED'].includes(String(job.status||'')) && !activeByJob.has(job.id))activeByJob.set(job.id,job);
    }
    state.jobs = Array.from(activeByJob.values());
    state.adapters = adapters.adapters || [];
    state.ready = ready.envelopes || [];
    state.deliveries = deliveries.deliveries || [];
    state.identityPeople = identity.people || [];
    state.nativeSummary = native.summary || {};
    state.acceptance = acceptance;
    state.events = [];
    setMode('live');
    setStatus('Live: review, handoff, and node drill-down APIs connected.');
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
    state.identityPeople = [];
    state.nativeSummary = {};
    state.workflow = null;
    state.workflowHistory = false;
    state.routingOptions = [
      {destination:'knowledge',label:'Knowledge',person_scoped:true},
      {destination:'timeline',label:'Timeline / events',person_scoped:true},
      {destination:'person',label:'People / identity',person_scoped:true},
      {destination:'financial',label:'Financial review',person_scoped:true,candidate:true},
      {destination:'medical',label:'Medical review',person_scoped:true,candidate:true},
      {destination:'calendar',label:'Calendar review',person_scoped:true,candidate:true},
      {destination:'relational',label:'Relational review',person_scoped:true,candidate:true},
      {destination:'calibration',label:'Calibration review',person_scoped:false,candidate:true},
      {destination:'growth',label:'Growth / learning',person_scoped:true},
      {destination:'multimodal',label:'Media analysis',person_scoped:true},
      {destination:'archive',label:'Project archive',person_scoped:false}
    ];
    state.allJobs = state.jobs;
    state.acceptance = null;
    setMode('fixture');
    setStatus('Fixture mode: review changes stay in this browser; dispatch is disabled.');
  }

  async function refresh() {
    const priorJob = state.selectedJob?.id;
    const priorArtifact = state.selectedArtifact?.id;
    const priorMode = state.mode;
    ++selectionEpoch;
    try { await loadLive(); }
    catch (_) { await loadFixture(); }
    state.selectedJob = null;
    state.selectedArtifact = null;
    state.nativeProjection = null;
    scopedReview = null;
    renderAll();
    if (pendingLink) {
      if (state.mode !== 'live') {
        setStatus('Linked migration job requires the live Ingest API. Refresh to retry.');
        return;
      }
      const target = pendingLink;
      await selectJob(target.jobId, target.artifactId);
    } else if (priorJob && state.mode !== 'live' && priorMode === 'live') {
      pendingLink = {jobId:priorJob,artifactId:priorArtifact};
      setStatus('Live job unavailable. Refresh to retry; no fixture substituted.');
    } else if (priorJob && (state.mode === 'live' ||
        state.jobs.some(j => j.id === priorJob) || state.allJobs.some(j => j.id === priorJob))) {
      await selectJob(priorJob, priorArtifact);
    }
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

  function renderCounts() {
    $('jobs-total').textContent = n('jobs_total');
    // Do not silently substitute historical disposition totals for active work.
    const count = key => Object.prototype.hasOwnProperty.call(state.summary,key)
      && typeof state.summary[key] === 'number' && Number.isSafeInteger(state.summary[key])
      && state.summary[key]>=0 ? String(state.summary[key]) : '—';
    $('review-total').textContent = count('artifacts_active_review_required');
    if($('quarantine-total')) $('quarantine-total').textContent = count('artifacts_active_quarantine');
    if($('historical-review-total')) $('historical-review-total').textContent = count('artifacts_review_required');
    if($('native-total')) $('native-total').textContent = Number(state.nativeSummary?.core_complete || 0);
    $('ready-total').textContent = state.ready.filter(row => row.adapter?.configured).length;
    $('delivered-total').textContent = state.deliveries.filter(d => d.status === 'DELIVERED').length;
    if($('work-active-total')) $('work-active-total').textContent = n('work_active_queue');
    if($('work-completed-total')) $('work-completed-total').textContent = n('work_completed');
  }

  function workflowLabel(stage) {
    return {
      staged:'Staged for processing',
      owner_review:'Needs your review',
      blocked:'Blocked before routing',
      ready_for_projection:'Approved · projecting into MSC',
      native_projection:'Projecting into MSC',
      projection_blocked:'Native projection blocked',
      verified:'Verified · complete',
      recycle_pending:'Reprocessing with new information',
      recycle_limit_reached:'Stopped safely · recycle limit reached',
      projection_handoff_stopped:'Master projection stopped · authorized recovery required',
      projection_cancelled:'Master projection cancelled',
      operator_recovery_hold:'Operator recovery hold',
      source_integrity_blocked:'Source integrity blocked',
      retired:'Retired from active work'
    }[String(stage||'')] || String(stage||'working').replaceAll('_',' ');
  }

  function workflowClass(workState) {
    const value=String(workState||'active');
    if(value==='completed')return 'good';
    if(value==='review')return 'warn';
    if(['blocked','dead_letter'].includes(value))return 'bad';
    if(value==='retired')return 'good';
    return '';
  }

  async function loadWorkflowView(includeHistory=false) {
    if(state.mode!=='live')return;
    try{
      state.workflow=await request(`${API}/workflow?limit=100&include_history=${includeHistory?'1':'0'}`);
      state.workflowHistory=Boolean(includeHistory);
      renderWorkflow();
    }catch(e){setStatus(`Workflow view failed: ${e.message}`)}
  }

  async function loadMoreWorkflow() {
    if(state.mode!=='live' || !state.workflow?.next_offset)return;
    const offset=state.workflow.next_offset;
    try{
      const page=await request(
        API+'/workflow?limit=100&offset='+encodeURIComponent(offset)
        +'&include_history='+(state.workflowHistory?'1':'0')
      );
      state.workflow={
        ...page,
        items:[...(state.workflow.items||[]),...(page.items||[])],
        offset:state.workflow.offset||0
      };
      renderWorkflow();
    }catch(e){setStatus('Could not load more workflow items: '+e.message)}
  }

  async function retryProjectionHandoff(jobId) {
    if(state.mode!=='live')return;
    try{
      await post(API+'/jobs/'+encodeURIComponent(jobId)+'/projection-retry',{
        note:'Owner retried automatic Master projection handoff'
      });
      setStatus('Master handoff retry queued. MSC will continue automatically.');
      await refresh();
    }catch(e){
      setStatus('Master handoff retry failed: '+e.message);
    }
  }

  async function recycleWorkflowArtifact(artifactId) {
    if(state.mode!=='live')return;
    if(!confirm('Run this artifact through one more bounded ingest pass? MSC will stop automatically if nothing changed or the recycle limit is reached.'))return;
    try{
      const result=await post(`${API}/artifacts/${encodeURIComponent(artifactId)}/recycle`,{
        reason:'Owner requested another bounded ingest pass from Control Center'
      });
      const wf=result.workflow||{};
      if(wf.recycle_started===false){
        setStatus(wf.recycle_reason==='no_new_delta'?'Recycle stopped: no new delta to process.':'Recycle stopped safely: recycle limit reached.');
      }else{
        setStatus(`Recycle pass ${wf.pass_no||'—'} started · ${wf.recycle_count||0}/${wf.max_recycles||0} recycle(s).`);
      }
      await refresh();
    }catch(e){setStatus(`Recycle blocked: ${e.message}`)}
  }

  function renderWorkflow() {
    const root=$('workflow-list'),metrics=$('workflow-metrics');
    if(!root||!metrics)return;
    const wf=state.workflow;
    $('workflow-active')?.classList.toggle('active',!state.workflowHistory);
    $('workflow-history')?.classList.toggle('active',state.workflowHistory);
    if(!wf){
      metrics.innerHTML='';
      root.innerHTML='<div class="notice">Live workflow state is unavailable.</div>';
      return;
    }
    const summary=wf.summary||state.summary||{};
    const cards=[
      ['Active',summary.work_active||0],
      ['Needs review',summary.work_review||0],
      ['Blocked',summary.work_blocked||0],
      ['Master handoff waiting',summary.projection_outbox_pending||0],
      ['Handoff stopped',summary.projection_outbox_dead_letter||0],
      ['Stopped safely',summary.work_dead_letter||0],
      ['Completed',summary.work_completed||0],
      ['Retired',summary.work_retired||0]
    ];
    metrics.innerHTML=cards.map(([label,value])=>`<div class="card"><div class="label">${esc(label)}</div><div class="value">${esc(value)}</div></div>`).join('');
    const items=wf.items||[];
    const moreButton=$('workflow-more');
    if(moreButton){
      moreButton.hidden=wf.next_offset===null || wf.next_offset===undefined;
      moreButton.textContent=moreButton.hidden
        ? 'All work shown'
        : 'Load more · showing '+items.length+' of '+(wf.total??items.length);
    }
    if(!items.length){
      root.innerHTML=`<div class="notice good">${state.workflowHistory?'No workflow history yet.':'Active ingest queue is clear.'}</div>`;
      return;
    }
    root.innerHTML=items.map(item=>{
      const stateClass=workflowClass(item.work_state);
      const pass=`pass ${item.pass_no||1} · recycle ${item.recycle_count||0}/${item.max_recycles||3}`;
      const handoffError=item.projection_handoff_error||'';
      const reason=item.blocked_reason||item.last_error||handoffError||'';
      const recycle=['completed','blocked'].includes(String(item.work_state||''));
      const retryHandoff=String(item.projection_handoff_status||'')==='dead_letter'
        || String(item.stage||'')==='projection_handoff_stopped';
      const adapterState={pending:'Adapter pending',in_flight:'Adapter in flight',retry_wait:'Adapter waiting to retry',
        uncertain:'Adapter outcome uncertain · reconcile',held:'Adapter blocked',exhausted:'Adapter stopped · budget exhausted',
        delivered:'Adapter receipt recorded',cancelled:'Adapter cancelled',superseded:'Adapter superseded'}[item.adapter_handoff_state]||'Adapter state unavailable';
      const handoffAttempts=item.projection_handoff_attempts
        ? ' · Master handoff '+item.projection_handoff_attempts+'/'+(item.projection_handoff_max_attempts||'—')
        : '';
      return `<div class="workflow-row ${esc(item.work_state||'active')}">
        <div><strong>${esc(item.relative_path||item.artifact_id)}</strong><span>${esc(item.source_name||item.job_id)} · ${esc(item.domain||'unclassified')} · ${esc(item.artifact_type||'artifact')}</span><small>${esc(item.person_ref||'person unresolved')} · ${esc(item.proposed_route||'route pending')}</small></div>
        <div><span class="workflow-stage ${stateClass}">${esc(workflowLabel(item.stage))}</span><small>${esc(pass+handoffAttempts)}${reason?' · '+esc(reason):''}</small><small>${esc(adapterState)}</small></div>
        <div class="actions"><button class="btn" data-work-open="${esc(item.job_id)}" data-work-artifact="${esc(item.artifact_id)}">Open</button>${retryHandoff?`<small>Scoped recovery required</small>`:''}${recycle&&!retryHandoff?`<button class="btn" data-work-recycle="${esc(item.artifact_id)}">Recycle</button>`:''}</div>
      </div>`;
    }).join('');
    root.querySelectorAll('[data-work-open]').forEach(button=>{
      button.onclick=()=>selectJob(button.dataset.workOpen,button.dataset.workArtifact);
    });
    root.querySelectorAll('[data-work-recycle]').forEach(button=>{
      button.onclick=()=>recycleWorkflowArtifact(button.dataset.workRecycle);
    });
    root.querySelectorAll('[data-work-handoff-retry]').forEach(button=>{
      button.onclick=()=>retryProjectionHandoff(button.dataset.workHandoffRetry);
    });
  }

  function renderAcceptance() {
    const report=state.acceptance;
    const title=$('acceptance-title'),summary=$('acceptance-summary'),metrics=$('acceptance-metrics'),checks=$('acceptance-checks');
    if(!title||!summary||!metrics||!checks)return;
    if(!report){
      title.textContent=state.mode==='live'?'Acceptance report unavailable':'Acceptance report requires live MSC';
      summary.textContent=state.mode==='live'?'The intake reconciliation endpoint did not return a report.':'Fixture mode does not represent native Fabric completion.';
      metrics.innerHTML='';
      checks.innerHTML='<div class="notice">No acceptance data loaded.</div>';
      return;
    }
    const status=String(report.status||'UNKNOWN');
    const statusView={
      COMPLETE:{label:'Caught up',cls:'good'},
      EMPTY_READY:{label:'Ready for data',cls:'good'},
      PROCESSING:{label:'Working',cls:'warn'},
      OWNER_REVIEW:{label:'Needs your review',cls:'warn'},
      BLOCKED:{label:'Blocked',cls:'bad'}
    }[status]||{label:status.replaceAll('_',' '),cls:'bad'};
    title.innerHTML=`<span class="${statusView.cls}">${esc(statusView.label)}</span>`;
    summary.textContent=report.success_definition||'';
    const c=report.counts||{};
    const cards=[
      ['Total data items',c.ingest_artifacts],
      ['Projectable now',c.projectable_artifacts],
      ['Needs owner review',c.owner_review_artifacts],
      ['Active work',c.workflow_active_queue],
      ['Processing',c.workflow_processing],
      ['Needs review',c.workflow_review],
      ['Blocked',c.workflow_blocked],
      ['Stopped safely',c.workflow_dead_letter],
      ['Completed',c.workflow_completed],
      ['Native complete',c.native_core_complete],
      ['Learning review',c.learning_pending],
      ['Identity review',c.identity_mentions_unresolved],
      ['Domain review',c.native_domain_candidates_pending],
      ['System review',c.system_definitions_pending]
    ];
    metrics.innerHTML=cards.map(([label,value])=>`<div class="card"><div class="label">${esc(label)}</div><div class="value">${esc(value??0)}</div></div>`).join('');
    const checkLabels={
      ingest_service:'Ingest service',
      native_projection:'Native projection',
      workflow_queue:'Work queue',
      routing_review:'Routing review',
      learning_review:'Learning review',
      training_curation:'Training curation',
      identity_resolution:'Identity resolution',
      system_registry:'System registry'
    };
    const detailLabels={
      active_queue:'active',
      processing:'processing',
      review:'needs review',
      blocked:'blocked',
      dead_letter:'stopped safely',
      completed:'completed',
      retired:'retired',
      drained:'queue clear',
      review_required:'routing review',
      quarantine:'quarantined',
      failed_jobs:'failed jobs',
      pending:'pending',
      approved:'approved',
      waiting_for_learning_review:'waiting for Learning review',
      pending_owner_curation:'waiting for training review',
      unresolved_ingest_mentions:'unresolved mentions',
      pending_owner_review:'waiting for owner review'
    };
    const blockerHelp={
      ingest_service_unavailable:['Ingest service unavailable','Check/recover the ingest container before retrying.'],
      ingest_workflow_state_unavailable:['Workflow state unavailable','Refresh after the ingest node update is running.'],
      ingest_artifact_inventory_truncated:['Artifact inventory incomplete','Refresh/reconcile after the ingest node finishes paging its inventory.'],
      ingest_artifact_inventory_unverified:['Artifact inventory could not be fully verified','Refresh/reconcile; do not treat a partial inventory as complete.'],
      failed_ingest_jobs:['One or more ingest jobs failed','Open the live work queue and inspect the failed source.'],
      quarantined_artifacts:['Artifacts are quarantined','Open the review queue, correct route/type/project, re-extract, then approve or reject.'],
      artifacts_missing_native_projection:['Projectable artifacts are missing native projection','Run Reconcile native.'],
      incomplete_native_projection:['Projectable artifacts have incomplete native projection','Run Reconcile native, then inspect blocked work if it remains.'],
      failed_core_projection:['A required native projection failed','Open blocked work for the exact artifact and retry after correcting its metadata.'],
      blocked_ingest_workflow:['Ingest workflow has blocked artifacts','Open blocked work and correct the artifact in the reviewer.'],
      dead_letter_ingest_workflow:['Master handoff stopped after bounded retries','Use Retry Master handoff on the stopped work item.']
    };
    const blockers=(report.blockers||[]);
    const blockerHtml=blockers.length
      ? '<div class="notice bad"><strong>What is blocking end-to-end completion</strong>'
        +blockers.map(code=>{const item=blockerHelp[code]||[String(code).replaceAll('_',' '),'Open the work queue for details.'];return '<span><b>'+esc(item[0])+'</b> · '+esc(item[1])+'</span>';}).join('')
        +'<div class="actions"><button class="btn primary" data-acceptance-reconcile>Reconcile native</button><button class="btn" data-acceptance-work>Open blocked work</button></div></div>'
      : '';
    checks.innerHTML=blockerHtml+((report.checks||[]).map(check=>{
      const checkClass=check.status==='pass'?'good':check.status==='attention'?'warn':'bad';
      const checkStatus=check.status==='pass'?'OK':check.status==='attention'?'Needs attention':'Blocked';
      const detail=Object.entries(check.detail||{})
        .filter(([key])=>key in detailLabels)
        .map(([key,value])=>`${detailLabels[key]}: ${value}`)
        .join(' · ');
      return `<div class="item"><strong class="${checkClass}">${esc(checkLabels[check.name]||check.name.replaceAll('_',' '))} · ${esc(checkStatus)}</strong><span>${esc(detail||'No action needed.')}</span></div>`;
    }).join('')||'<div class="notice">No acceptance checks were returned.</div>');
    checks.querySelector('[data-acceptance-reconcile]')?.addEventListener('click',()=>reconcileNative());
    checks.querySelector('[data-acceptance-work]')?.addEventListener('click',()=>{
      $('workflow-active')?.click();
      $('workflow-list')?.scrollIntoView({behavior:'smooth',block:'start'});
    });
    if((report.counts?.external_handoffs_unconfigured||0)>0){
      checks.innerHTML+=`<div class="item"><strong>Optional external adapters</strong><span>${esc(report.counts.external_handoffs_unconfigured)} approved external handoff(s) have no configured adapter. This does not block native MSC completion.</span></div>`;
    }
  }

  function renderAdapters() {
    const root = $('adapters');
    if (!state.adapters.length) { root.innerHTML = '<div class="notice">No adapter registry loaded.</div>'; return; }
    root.innerHTML = state.adapters.map(a => {
      const domainLabels=(a.domains||[]).map(domain=>{
        const option=(state.routingOptions||[]).find(item=>item.destination===domain);
        return option?.label||String(domain).replaceAll('_',' ');
      });
      const endpoint=a.endpoint
        ? a.endpoint
        : a.endpoint_source==='environment'
          ? 'Destination inherited from deployment settings'
          : 'Destination URL not configured';
      return '<button class="adapter" data-adapter-id="'+esc(a.adapter_id)+'">'+
        '<strong>'+esc(a.title || 'External destination')+'</strong>'+
        '<span class="'+(a.configured?'good':a.enabled===false?'bad':'warn')+'">'+(a.configured?'READY':a.enabled===false?'DISABLED':'NEEDS SETUP')+'</span>'+
        '<span>'+esc(endpoint)+'</span>'+
        '<small>'+esc(domainLabels.join(' · ') || 'No destination types selected')+'</small>'+
      '</button>';
    }).join('');
    root.querySelectorAll('[data-adapter-id]').forEach(button=>{
      button.onclick=()=>openAdapterEditor(button.dataset.adapterId);
    });
  }

  function adapterDomainCatalog() {
    const known=[...(state.routingOptions||[])];
    if(!known.some(x=>x.destination==='archive')){
      known.push({destination:'archive',label:'Project archive',person_scoped:false});
    }
    return known.filter(x=>x.destination!=='unclassified');
  }

  function renderAdapterDomainChoices(selected=[]) {
    const root=$('adapter-domain-options');if(!root)return;
    const selectedSet=new Set(selected||[]);
    root.innerHTML=adapterDomainCatalog().map(item=>
      '<label class="choice"><input type="checkbox" data-adapter-domain="'+esc(item.destination)+'" '+(selectedSet.has(item.destination)?'checked':'')+'> '+esc(item.label||item.destination)+'</label>'
    ).join('');
  }

  function selectedAdapterDomains() {
    return Array.from(document.querySelectorAll('[data-adapter-domain]:checked'))
      .map(input=>input.dataset.adapterDomain)
      .filter(Boolean);
  }

  function defaultAdapterRoutes(domains) {
    const routes=[];
    for(const domain of domains){
      if(['financial','medical','calendar','relational'].includes(domain)){
        routes.push(domain+'/candidates');
      }else if(domain==='calibration'){
        routes.push('calibration/candidates');
      }else if(domain==='person'){
        routes.push('person','people');
      }else if(domain==='archive'){
        routes.push('archive','project');
      }else{
        routes.push(domain);
      }
    }
    return Array.from(new Set(routes));
  }

  function adapterSlug(value) {
    return String(value||'').trim().toLowerCase()
      .replace(/[^a-z0-9]+/g,'-')
      .replace(/^-+|-+$/g,'')
      .slice(0,64);
  }

  function openAdapterEditor(adapterId=null) {
    const item=adapterId?state.adapters.find(a=>a.adapter_id===adapterId):null;
    state.selectedAdapter=item||null;
    $('adapter-editor').hidden=false;
    $('adapter-editor-title').textContent=item?('Edit '+(item.title||item.adapter_id)):'New adapter';
    $('adapter-id').value=item?.adapter_id||'';
    $('adapter-id').disabled=Boolean(item);
    $('adapter-title').value=item?.title||'';
    const inheritedEndpoint=item?.endpoint_source==='environment';
    $('adapter-endpoint').value=inheritedEndpoint?'':(item?.endpoint||'');
    $('adapter-endpoint').placeholder=inheritedEndpoint&&item?.endpoint
      ? 'Inherited from environment · '+item.endpoint
      : 'http://service.internal/ingest';
    renderAdapterDomainChoices(item?.domains||[]);
    $('adapter-domains').value=(item?.domains||[]).join(', ');
    $('adapter-routes').value=(item?.route_prefixes||[]).join(', ');
    $('adapter-description').value=item?.description||'';
    $('adapter-enabled').checked=item?.enabled!==false;
    $('adapter-disable').hidden=!item || item.adapter_id==='calibration-candidate-registry';
    $('adapter-editor-status').textContent=item?.endpoint_source==='environment'
      ? 'This lane currently inherits its destination URL from deployment settings. Entering a URL here creates a persistent override.'
      : 'Choose what this service handles. Normal route mappings are generated automatically.';
    $('adapter-editor').scrollIntoView({behavior:'smooth',block:'nearest'});
  }

  function closeAdapterEditor() {
    state.selectedAdapter=null;
    $('adapter-editor').hidden=true;
  }

  function csvList(value) {
    return String(value||'').split(',').map(x=>x.trim()).filter(Boolean);
  }

  async function saveAdapter() {
    if(state.mode!=='live'){setStatus('Adapter changes require the live ingest API.');return}
    const title=String($('adapter-title').value||'').trim();
    const existingId=String($('adapter-id').value||'').trim().toLowerCase();
    const adapterId=existingId || adapterSlug(title);
    const domains=selectedAdapterDomains();
    const advancedRoutes=csvList($('adapter-routes').value);
    const routes=advancedRoutes.length?advancedRoutes:defaultAdapterRoutes(domains);
    if(!adapterId){$('adapter-editor-status').textContent='Give this destination a display name first.';return}
    if(!domains.length && !routes.length){$('adapter-editor-status').textContent='Choose at least one destination type.';return}
    const body={
      adapter_id:adapterId,
      title:title||adapterId,
      endpoint:String($('adapter-endpoint').value||'').trim(),
      domains,
      route_prefixes:routes,
      description:String($('adapter-description').value||'').trim(),
      enabled:Boolean($('adapter-enabled').checked)
    };
    try{
      const url=state.selectedAdapter ? API+'/adapters/'+encodeURIComponent(adapterId) : API+'/adapters';
      const result=await post(url,body);
      state.adapters=result.adapters||state.adapters;
      renderAdapters();
      const saved=result.adapter||state.adapters.find(a=>a.adapter_id===adapterId);
      state.selectedAdapter=saved||null;
      const resumed=Boolean(result.handoff_retry_scheduled);
      $('adapter-editor-status').textContent='Saved '+(saved?.title||adapterId)+'. '+(
        resumed
          ? 'MSC is automatically checking already-approved work for this destination now.'
          : 'MSC will use these destination choices for future approved handoffs.'
      );
      setStatus('Adapter registry updated · '+(saved?.title||adapterId)+(resumed?' · approved backlog resume started.':'.'));
      await refresh();
      openAdapterEditor(adapterId);
    }catch(e){
      $('adapter-editor-status').textContent='Adapter save blocked: '+e.message;
      setStatus('Adapter save blocked: '+e.message);
    }
  }

  async function disableAdapter() {
    const item=state.selectedAdapter;
    if(!item || state.mode!=='live')return;
    if(!confirm('Disable adapter '+item.adapter_id+'? Existing receipts remain preserved.'))return;
    try{
      const result=await request(API+'/adapters/'+encodeURIComponent(item.adapter_id),{method:'DELETE'});
      state.adapters=result.adapters||state.adapters;
      closeAdapterEditor();
      renderAdapters();
      setStatus('Adapter disabled · '+item.adapter_id+'.');
      await refresh();
    }catch(e){setStatus('Adapter disable blocked: '+e.message)}
  }

  function dispositionClass(value) {
    const x = String(value || '');
    if (x.includes('APPROVED') || x === 'AUTO_STAGE' || x === 'DELIVERED') return 'good';
    if (x === 'QUARANTINE' || x === 'REJECTED' || x === 'FAILED' || x === 'DEAD_LETTER') return 'bad';
    return 'warn';
  }

  function renderQueue() {
    const root = $('queue'); root.innerHTML = '';
    if (!state.jobs.length) { root.innerHTML = '<div class="notice">No ingest jobs.</div>'; return; }
    for (const job of state.jobs) {
      const row = document.createElement('button');
      row.className = `queue-row${state.selectedJob?.id===job.id?' active':''}`;
      const count = job.artifact_count ?? job.artifacts?.length ?? job.summary?.artifact_count ?? 0;
      const activeCount = job.active_artifact_count ?? job.summary?.active_artifact_count;
      const countLabel = Number.isFinite(Number(activeCount)) && Number(activeCount)!==Number(count)
        ? Number(activeCount)+' active · '+Number(count)+' total'
        : Number(count)+' artifact(s)';
      const handoff = job.summary?.handoff?.status;
      row.innerHTML = `<span><strong>${esc(job.source_name)}</strong><small>${esc(countLabel)} · ${esc(job.status)}${handoff?' · handoff '+esc(handoff):''}</small></span><span class="project"><small>${esc(job.source_project || 'unknown project')}</small></span><span class="badge ${dispositionClass(job.disposition)}">${esc(job.disposition)}</span>`;
      row.onclick = () => selectJob(job.id);
      root.appendChild(row);
    }
  }

  async function selectJob(jobId, artifactId = null) {
    pendingLink = null;
    const epoch = ++selectionEpoch;
    state.selectedJob = null;
    state.selectedArtifact = null;
    state.nativeProjection = null;
    scopedReview = null;
    renderQueue(); renderJob(); renderArtifact(); renderHandoff(); renderDeliveries();
    let job = state.jobs.find(j => j.id === jobId) || state.allJobs.find(j => j.id === jobId);
    if (state.mode === 'live') {
      try { job = (await request(`${API}/jobs/${encodeURIComponent(jobId)}`)).job; }
      catch (e) {
        if(epoch===selectionEpoch) setStatus(`Job detail failed: ${e.message}`);
        return;
      }
    }
    if(epoch!==selectionEpoch)return;
    if(!job || job.id!==jobId){setStatus('Requested job is unavailable.');return}
    state.selectedJob = job;
    renderQueue(); renderJob();
    await loadEvents(jobId);
    if(epoch!==selectionEpoch)return;
    if(artifactId){
      if(!job.artifacts?.some(a=>a.id===artifactId)){
        setStatus('Requested artifact does not belong to the selected job. No substitute selected.');
        return;
      }
      await selectArtifact(artifactId);
    }else if(job.artifacts?.length)await selectArtifact(job.artifacts[0].id);
  }

  function renderJob() {
    const job = state.selectedJob;
    $('job-title').textContent = job?.source_name || 'Nothing selected';
    $('open-job-node').hidden = !job;
    $('open-job-node').href = job ? `/master/node?node=job&id=${encodeURIComponent(job.id)}` : '/master/node?node=ingest';
    const handoff=job?.summary?.handoff||{};
    const handoffDetail=handoff.status
      ? `${esc(handoff.status)} · delivered ${esc(handoff.delivered_count??0)} · blocked ${esc(handoff.blocked_count??0)}`
      : '—';
    $('job-inspector').innerHTML = job ? [
      ['Project',job.source_project || '—'],['Job ID',job.id],['Status',job.status],['Disposition',job.disposition],['Handoff',handoffDetail],['Source SHA-256',`<span class="mono">${esc(job.source_sha256 || '')}</span>`]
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
    const jobId = state.selectedJob?.id;
    let artifact = state.selectedJob?.artifacts?.find(x => x.id === id);
    if (!artifact) return;
    const epoch = ++selectionEpoch;
    state.selectedArtifact = null;
    state.nativeProjection = null;
    scopedReview = null;
    renderJob(); renderArtifact(); renderHandoff(); renderDeliveries();
    let nativeProjection = null;
    let review = null;
    if (state.mode === 'live') {
      const base = encodeURIComponent(id);
      try {
        artifact = (await request(`${API}/artifacts/${base}`)).artifact;
        if(!artifact || artifact.id!==id || (artifact.job_id && artifact.job_id!==jobId))
          throw new Error('Artifact identity mismatch');
      } catch(e){
        if(epoch===selectionEpoch)setStatus(`Artifact detail failed: ${e.message}`);
        return;
      }
      const [native, promotion, deliveries] = await Promise.allSettled([
        request(`/api/native-ingest/projections?artifact_id=${base}`),
        request(`${API}/promotions/${base}`),
        request(`${API}/deliveries?artifact_id=${base}&limit=500`)
      ]);
      nativeProjection = native.status==='fulfilled' ? native.value : null;
      const envelope = promotion.status==='fulfilled' ? promotion.value.promotion : null;
      const approved = envelope?.artifact_id===id ? envelope : null;
      review = {
        artifactId:id,
        promotion:approved,
        promotionStatus:approved?'loaded':promotion.status==='rejected' &&
          promotion.reason?.payload?.error==='approved_promotion_not_found'?'not_approved':'unavailable',
        deliveries:deliveries.status==='fulfilled' && Array.isArray(deliveries.value.deliveries)
          ? deliveries.value.deliveries.filter(d=>d.artifact_id===id) : null
      };
    }
    if(epoch!==selectionEpoch || state.selectedJob?.id!==jobId)return;
    state.selectedArtifact = artifact;
    state.nativeProjection = nativeProjection;
    scopedReview = review;
    renderJob(); renderArtifact(); renderHandoff(); renderDeliveries();
  }

  function routeForPerson(a, personId) {
    const current=String(a.effective_route || a.proposed_route || '').trim();
    if(current.includes('/unassigned')) return current.replace('/unassigned', `/${personId}`);
    if(current.endsWith('unassigned')) return current.slice(0,-10)+personId;
    const domain=String(a.domain || 'person').trim().toLowerCase() || 'person';
    return `${domain}/${personId}`;
  }

  function identitySuggestion(a) {
    if(!a) return null;
    const path=String(a.relative_path || '').toLowerCase();
    const normalizedPath=path.replace(/[^a-z0-9]+/g,'-');
    for(const p of state.identityPeople || []){
      const values=[p.person_id,p.display_name].filter(Boolean).map(x=>String(x).toLowerCase().replace(/[^a-z0-9]+/g,'-')).filter(Boolean);
      if(values.some(v=>normalizedPath.includes(v))) return p;
    }
    return null;
  }

  async function saveArtifactPeople(approveAfter=false) {
    const a=state.selectedArtifact;
    const personId=$('identity-person')?.value || '';
    const role=$('identity-role')?.value || 'participant';
    if(!a || !personId){setStatus('Choose a Human Identity person first.');return}
    const person=(state.identityPeople||[]).find(p=>p.person_id===personId);
    const existing=Array.isArray(a.people)?a.people.map(item=>({
      person_ref:item.person_ref,
      relationship_role:item.relationship_role || 'related',
      confidence:Number(item.confidence ?? 1),
      source:item.source || 'owner_review'
    })):[];
    const filtered=existing.filter(item=>!(item.person_ref===personId && item.relationship_role===role));
    filtered.push({person_ref:personId,relationship_role:role,confidence:1.0,source:'owner_review'});
    try{
      const peopleResult=await post(`${API}/artifacts/${encodeURIComponent(a.id)}/people`,{
        actor:'control-center',people:filtered,
        note:`Owner linked ${person?.display_name || personId} as ${role}`
      });
      let approvalResult=null;
      if(approveAfter && a.status!=='APPROVED'){
        approvalResult=await post(`${API}/artifacts/${encodeURIComponent(a.id)}/approve`,{
          actor:'control-center',note:`Approved after people review: ${person?.display_name || personId}`
        });
      }
      const handoff=(approvalResult||peopleResult).handoff||{};
      if(handoff.state==='DELIVERED')setStatus(approveAfter?'Person relationship saved, artifact approved, and handoff delivered automatically.':'Person relationship saved and the approved handoff revision delivered automatically.');
      else if(handoff.state==='IN_PROGRESS')setStatus('Person relationship saved · approved handoff is already in progress.');
      else if(handoff.state==='WAITING_FOR_ADAPTER')setStatus('Person relationship saved · approved work is waiting for adapter configuration and will resume automatically.');
      else if(handoff.state==='WORKFLOW_STOPPED')setStatus('Person relationship saved, but ingest is safely stopped at '+String(handoff.workflow_stage||'the current workflow stage')+'. Resolve that stop before external handoff.');
      else setStatus(approveAfter?'Person relationship saved and artifact approved.':'Person relationship saved. Native MSC projections are being refreshed.');
      const jobId=state.selectedJob?.id || a.job_id;
      await refresh();
      await selectJob(jobId,a.id);
    }catch(e){setStatus(`Person relationship update blocked: ${e.message}`)}
  }

  async function removeArtifactPerson(personRef,role) {
    const a=state.selectedArtifact;if(!a)return;
    const people=(Array.isArray(a.people)?a.people:[]).filter(item=>!(
      String(item.person_ref||'')===String(personRef||'') &&
      String(item.relationship_role||'related')===String(role||'related')
    )).map(item=>({
      person_ref:item.person_ref,relationship_role:item.relationship_role || 'related',
      confidence:Number(item.confidence ?? 1),source:item.source || 'owner_review'
    }));
    try{
      const result=await post(`${API}/artifacts/${encodeURIComponent(a.id)}/people`,{
        actor:'control-center',people,note:`Owner removed ${personRef} as ${role}`
      });
      const handoff=result.handoff||{};
      setStatus(handoff.state==='DELIVERED'
        ? 'Person relationship removed and the approved handoff revision delivered automatically.'
        : handoff.state==='WAITING_FOR_ADAPTER'
          ? 'Person relationship removed · approved work is waiting for adapter configuration and will resume automatically.'
          : handoff.state==='WORKFLOW_STOPPED'
            ? 'Person relationship removed, but ingest is safely stopped. Resolve the workflow stop before external handoff.'
            : 'Person relationship removed. Native MSC projections are being refreshed.');
      const jobId=state.selectedJob?.id || a.job_id;
      await refresh();
      await selectJob(jobId,a.id);
    }catch(e){setStatus(`Person relationship update blocked: ${e.message}`)}
  }

  function renderArtifact() {
    const a=state.selectedArtifact;
    $('artifact-title').textContent=a?.relative_path || 'Select an artifact';
    $('open-artifact-node').hidden = !a;
    $('open-artifact-node').href = a ? `/master/node?node=artifact&id=${encodeURIComponent(a.id)}` : '/master/node?node=ingest';
    const preview=$('artifact-preview');
    const identity=$('identity-resolution');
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
        ['Destination',esc(a.effective_domain || a.domain || 'unclassified')],
        ['Original classification',esc(a.classification_domain || a.domain || 'unclassified')],
        ['Reason',esc(a.reason)],['SHA-256',`<span class="mono">${esc(a.sha256)}</span>`]
      ].map(([k,v])=>`<dt>${esc(k)}</dt><dd>${v ?? '—'}</dd>`).join('');

      const modality=mm.modality || (String(a.media_type||'').startsWith('image/')?'image':'');
      if(state.mode==='live' && modality==='image'){
        preview.hidden=false;
        preview.innerHTML=`<img src="${API}/artifacts/${encodeURIComponent(a.id)}/preview" alt="Staged preview of ${esc(a.relative_path)}">`;
      }else{
        preview.hidden=true;
        preview.innerHTML='';
      }

      const effectivePerson=a.effective_person_ref ?? a.person_ref ?? null;
      const people=state.identityPeople || [];
      const linked=Array.isArray(a.people)?a.people:[];
      const peopleTerminal=a.status==='SUPERSEDED';
      const linkedHtml=linked.length?linked.map(item=>{
        const p=people.find(x=>x.person_id===item.person_ref);
        const name=p?.display_name || item.person_ref;
        const remove=peopleTerminal?'':`<button class="btn" data-remove-person="${esc(item.person_ref)}" data-remove-role="${esc(item.relationship_role||'related')}">Remove</button>`;
        return `<div class="item"><strong>${esc(name)}</strong><span>${esc(item.relationship_role||'related')} · confidence ${esc(item.confidence ?? '—')} · ${esc(item.source||'unknown source')}</span>${remove}</div>`;
      }).join(''):'<div class="notice">No people are linked to this artifact yet.</div>';
      if(people.length && !peopleTerminal){
        const suggestion=identitySuggestion(a);
        const options=people.map(p=>`<option value="${esc(p.person_id)}">${esc(p.display_name || p.person_id)} · ${esc(p.person_id)}</option>`).join('');
        const suggested=suggestion ? `<span class="good">Path-based suggestion: ${esc(suggestion.display_name || suggestion.person_id)}. This is filename/path evidence only, not image recognition.</span>` : '';
        identity.className=`identity-resolution${linked.length?' resolved':''}`;
        identity.innerHTML=`<strong>People in / related to this artifact</strong><span>${a.status==='APPROVED'?'Approved does not lock identity metadata. Add, remove, or correct people and MSC will re-project the artifact.':'Link everyone who participates in, appears in, authored, received, or is mentioned by the artifact.'}</span>${suggested}<div class="list">${linkedHtml}</div><div class="actions"><select id="identity-person"><option value="">Choose person…</option>${options}</select><select id="identity-role"><option value="participant">participant</option><option value="subject">subject</option><option value="sender">sender</option><option value="recipient">recipient</option><option value="mentioned">mentioned</option><option value="depicted">depicted</option><option value="author">author</option><option value="related">related</option><option value="uploader">uploader</option></select><button class="btn" id="assign-person">Add person</button>${a.status==='STAGED'?'<button class="btn primary" id="assign-approve">Add + approve</button>':''}<a class="btn" href="/master/people">Manage people</a></div>`;
        if(suggestion) $('identity-person').value=suggestion.person_id;
        $('assign-person').onclick=()=>saveArtifactPeople(false);
        if($('assign-approve')) $('assign-approve').onclick=()=>saveArtifactPeople(true);
        document.querySelectorAll('[data-remove-person]').forEach(button=>{
          button.onclick=()=>removeArtifactPerson(button.dataset.removePerson,button.dataset.removeRole);
        });
      }else{
        identity.className=linked.length?'identity-resolution resolved':'identity-resolution';
        identity.innerHTML=`<strong>Artifact people</strong><span>${peopleTerminal?'Superseded artifacts are immutable.':'No authoritative Human Identity people are available yet.'}</span><div class="list">${linkedHtml}</div>${peopleTerminal?'':'<div class="actions"><a class="btn primary" href="/master/people">Add a person</a></div>'}`;
      }
    } else {
      $('artifact-inspector').innerHTML='';
      preview.hidden=true; preview.innerHTML='';
      identity.className=''; identity.innerHTML='';
    }
    const terminal = !a || ['REJECTED','SUPERSEDED'].includes(a.status);
    $('approve').disabled = terminal || a.status === 'APPROVED';
    $('reroute').disabled = terminal;
    $('reject').disabled = terminal;
    if(!a) $('routing-editor').hidden=true;
  }

  function currentPromotion() {
    const id=state.selectedArtifact?.id; if (!id) return null;
    if(state.mode==='live')return scopedReview?.artifactId===id ? scopedReview.promotion : null;
    return state.ready.find(x=>x.artifact_id===id) || fixturePromotion(state.selectedArtifact);
  }

  function renderHandoff() {
    const promotion=currentPromotion();
    const box=$('handoff-state'), inspector=$('handoff-inspector');
    const native=state.nativeProjection;
    const projections=native?.projections || [];
    const nativeRows=projections.length?projections.map(p=>{
      const status=String(p.status||'unknown');
      const cls=['failed','blocked','analysis_failed'].includes(status)?'bad':(status.startsWith('pending')||status==='unassigned'||status.includes('owner_review')?'warn':'good');
      const candidateIds=Array.isArray(p.detail?.candidate_observation_ids)?p.detail.candidate_observation_ids.filter(Boolean):[];
      const detail=p.detail?.project || (p.detail?.person_refs||[]).join(', ') || p.detail?.reason || '';
      const reviewLink=candidateIds.length
        ? `<small><a href="/master/learning">Review ${candidateIds.length} Learning candidate(s) →</a></small>`
        : (p.destination==='system_registry' && status.includes('owner_review')
            ? '<small><a href="/master/learning">Review parsed system candidate →</a></small>'
            : (p.destination==='identity_context' && (status.includes('review') || status.includes('unresolved'))
                ? '<small><a href="/master/people">Resolve person mentions →</a></small>'
                : ''));
      return `<div class="item"><strong class="${cls}">${esc(p.destination)} · ${esc(status)}</strong><span>${esc(detail)}</span>${reviewLink}</div>`;
    }).join(''):'<div class="notice">Native projection state has not been recorded yet.</div>';

    if (!promotion) {
      box.className=`notice ${native?.core_projection_complete?'good':'warn'}`;
      box.innerHTML=native?.core_projection_complete
        ? '<b>Native MSC intake is stored.</b> This artifact is not yet approved for optional external handoff.'
        : '<b>Native MSC projection is incomplete or pending.</b> Review the destination ledger below.';
      const unknown=state.mode==='live' && scopedReview?.promotionStatus==='unavailable';
      if(unknown)box.innerHTML='<b>Approved handoff status unavailable.</b> Refresh this artifact before validating or retrying.';
      inspector.innerHTML=`<dt>Native destinations</dt><dd>${nativeRows}</dd>`;
      $('validate').disabled=true;
      $('dispatch').disabled=true;
      return;
    }

    const a=promotion.adapter || {};
    const configured=Boolean(a.configured);
    box.className=`notice ${native?.core_projection_complete?'good':'warn'}`;
    box.innerHTML=native?.core_projection_complete
      ? '<b>Native MSC projection complete.</b> External adapter delivery is optional.'
      : '<b>Native MSC projection is incomplete or pending.</b> External adapter state does not determine internal storage.';
    const externalState=configured?'configured':(a.adapter_id?'not configured':'no matching external adapter');
    inspector.innerHTML=[
      ['Native destinations',nativeRows],
      ['External adapter',esc(a.title || a.adapter_id || 'None required for native MSC')],
      ['External state',esc(externalState)],
      ['Decision',esc(promotion.approval?.decision_id)],
      ['Effective person',esc(promotion.approval?.effective_person_ref)],
      ['Effective route',`<span class="mono">${esc(promotion.approval?.effective_route)}</span>`]
    ].map(([k,v])=>`<dt>${esc(k)}</dt><dd>${v ?? '—'}</dd>`).join('');
    $('validate').disabled = state.mode!=='live' || !a.adapter_id;
    $('dispatch').disabled = state.mode!=='live' || !configured;
  }

  function renderDeliveries() {
    const id=state.selectedArtifact?.id;
    if(!id && state.selectedJob){
      $('deliveries').innerHTML='<div class="notice">Select an artifact to see its delivery history.</div>';
      return;
    }
    if(id && state.mode==='live' && (scopedReview?.artifactId!==id || scopedReview.deliveries===null)){
      $('deliveries').innerHTML='<div class="notice">Artifact delivery history unavailable. Refresh to retry the lookup.</div>';
      return;
    }
    const rows=id && state.mode==='live' ? scopedReview.deliveries : state.deliveries.filter(d=>!id || d.artifact_id===id);
    $('deliveries').innerHTML = rows.length ? rows.map(d=>{
      const inner=`<strong class="${dispositionClass(d.status)}">${esc(d.status)} · ${esc(d.adapter_id || 'no adapter')}</strong><span>${esc(d.created_at || '')}${d.receipt_id?` · receipt=${esc(d.receipt_id)}`:''}</span>${d.error?`<small class="bad">${esc(d.error)}</small>`:''}`;
      return d.receipt_id ? `<a class="item node-link" href="/master/node?node=receipt&id=${encodeURIComponent(d.receipt_id)}">${inner}</a>` : `<div class="item">${inner}</div>`;
    }).join('') : '<div class="notice">No delivery attempts returned for this selection.</div>';
    if(id && state.mode==='live' && rows.length===500)$('deliveries').innerHTML+='<div class="notice">Showing up to 500 latest attempts.</div>';
  }

  async function loadEvents(jobId) {
    if (state.mode==='live') {
      let events=[];
      try { events=(await request(`${API}/events?job_id=${encodeURIComponent(jobId)}`)).events || []; }
      catch (_) {}
      if(state.selectedJob?.id!==jobId)return;
      state.events=events;
    }
    renderAudit();
  }

  function renderAudit() {
    const rows=state.events.filter(e=>!state.selectedJob || e.job_id===state.selectedJob.id);
    $('audit').innerHTML=rows.length?rows.map(e=>`<div class="item"><strong>${esc(e.event_type)}</strong><span>${esc(e.created_at || '')} · ${esc(e.artifact_id || e.job_id || '')}</span></div>`).join(''):'<div class="notice">No audit events loaded.</div>';
  }

  function renderAll() { renderCounts(); renderWorkflow(); renderAcceptance(); renderPreflight(); renderAdapters(); renderQueue(); renderJob(); renderArtifact(); renderHandoff(); renderDeliveries(); renderAudit(); }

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

  function routingDestinationLabel(value) {
    const item=(state.routingOptions||[]).find(x=>x.destination===value);
    return item?.label || String(value||'Unclassified');
  }

  function updateRoutingPreview() {
    const destination=$('route-destination')?.value||'unclassified';
    const option=(state.routingOptions||[]).find(x=>x.destination===destination)||{};
    const personSelect=$('route-person');
    if(personSelect) personSelect.disabled=option.person_scoped===false;
    const personId=option.person_scoped===false?'':(personSelect?.value||'');
    const person=(state.identityPeople||[]).find(x=>x.person_id===personId);
    const personText=option.person_scoped===false
      ? 'not person-scoped'
      : personId ? (person?.display_name || personId) : 'unassigned for now';
    $('route-preview').innerHTML='<strong>'+esc(routingDestinationLabel(destination))+'</strong> · '+esc(personText)+'. MSC will build and validate the internal route automatically.';
  }

  function openRoutingEditor() {
    const a=state.selectedArtifact;if(!a)return;
    const destinations=(state.routingOptions||[]).filter(x=>x.destination!=='unclassified');
    $('route-destination').innerHTML=destinations.map(item=>
      '<option value="'+esc(item.destination)+'">'+esc(item.label||item.destination)+'</option>'
    ).join('');
    const people=(state.identityPeople||[]);
    $('route-person').innerHTML='<option value="">Unassigned for now</option>'+people.map(p=>
      '<option value="'+esc(p.person_id)+'">'+esc(p.display_name||p.person_id)+'</option>'
    ).join('');
    const currentRoute=String(a.effective_route||a.proposed_route||'').replace(/^\/+|\/+$/g,'');
    const systemCurrent=destinations.find(x=>x.system_adapter&&x.route_prefix&&(
      currentRoute===String(x.route_prefix).replace(/^\/+|\/+$/g,'')
      || currentRoute.startsWith(String(x.route_prefix).replace(/^\/+|\/+$/g,'')+'/')
    ));
    const current=systemCurrent?.destination||String(a.effective_domain||a.domain||'knowledge');
    if(destinations.some(x=>x.destination===current)) $('route-destination').value=current;
    const person=String(a.effective_person_ref||'');
    if(person && people.some(x=>x.person_id===person)) $('route-person').value=person;
    $('route-type').value=String(a.effective_artifact_type||a.artifact_type||'');
    $('route-project').value=String(state.selectedJob?.source_project||'');
    $('route-reanalyze').checked=true;
    $('routing-editor').hidden=false;
    updateRoutingPreview();
    $('routing-editor').scrollIntoView({behavior:'smooth',block:'nearest'});
  }

  function closeRoutingEditor() {
    $('routing-editor').hidden=true;
  }

  async function saveGuidedRouting(approve=false) {
    const a=state.selectedArtifact;if(!a)return;
    const destination=$('route-destination').value;
    const option=(state.routingOptions||[]).find(x=>x.destination===destination)||{};
    const personRef=option.person_scoped===false?'':$('route-person').value;
    const artifactType=String($('route-type').value||'').trim();
    const sourceProject=String($('route-project').value||'').trim();
    const reanalyze=Boolean($('route-reanalyze').checked);
    if(state.mode==='fixture'){
      a.effective_domain=destination;
      a.effective_person_ref=personRef||null;
      a.effective_artifact_type=artifactType||a.artifact_type;
      state.selectedJob.source_project=sourceProject||null;
      if(approve){a.status='APPROVED';a.disposition='APPROVED_FOR_DOWNSTREAM_IMPORT'}
      else {a.status='STAGED';a.disposition='REVIEW_REQUIRED'}
      closeRoutingEditor();
      renderArtifact();
      setStatus('Fixture simulation: reviewer correction applied locally.');
      return;
    }
    try{
      const result=await post(`${API}/artifacts/${encodeURIComponent(a.id)}/review-update`,{
        actor:'control-center',
        destination,
        person_ref:personRef,
        artifact_type:artifactType,
        source_project:sourceProject,
        reanalyze,
        approve,
        note:'Owner corrected destination/type/project in ingest reviewer'
      });
      closeRoutingEditor();
      const handoff=result.handoff||{};
      const suffix=approve
        ? (handoff.state==='DELIVERED'?' · external handoff delivered'
          : handoff.state==='WAITING_FOR_ADAPTER'?' · native approved; optional adapter not configured'
          : ' · approved and queued for native verification')
        : ' · queued for reprojection';
      setStatus('Reviewer correction saved'+(reanalyze?' · source re-extracted':'')+suffix+'.');
      const jobId=result.job?.id||state.selectedJob?.id||a.job_id;
      await refresh();
      await selectJob(jobId,a.id);
    }catch(e){setStatus(`Reviewer correction blocked: ${e.message}`)}
  }

  async function review(action) {
    const a=state.selectedArtifact; if (!a) return;
    if(action==='reroute'){
      openRoutingEditor();
      return;
    }
    if (state.mode==='fixture') {
      if (action==='approve') {
        a.status='APPROVED'; a.disposition='APPROVED_FOR_DOWNSTREAM_IMPORT'; a.latest_decision={decision_id:'fixture-'+Date.now(),action:'APPROVE',person_ref:a.effective_person_ref ?? a.person_ref};
      } else { a.status='REJECTED'; a.disposition='REJECTED'; }
      renderAll(); setStatus(`Fixture simulation: ${action} applied locally only.`); return;
    }
    const body={actor:'control-center'};
    try {
      const result=await post(`${API}/artifacts/${encodeURIComponent(a.id)}/${action}`,body);
      if(action==='approve'){
        const handoff=result.handoff||{};
        if(handoff.state==='DELIVERED')setStatus('Approval recorded · configured handoff delivered automatically.');
        else if(handoff.state==='IN_PROGRESS')setStatus('Approval recorded · configured handoff is already in progress.');
        else if(handoff.state==='WAITING_FOR_ADAPTER')setStatus('Approval recorded · waiting for adapter configuration; MSC will resume it automatically when configured.');
        else if(handoff.state==='FAILED')setStatus('Approval recorded · automatic handoff needs attention; the approval remains queued for retry.');
        else if(handoff.state==='WORKFLOW_STOPPED')setStatus('Approval recorded, but ingest is safely stopped at '+String(handoff.workflow_stage||'the current workflow stage')+'. Resolve that stop before external handoff.');
        else setStatus('Approval recorded · native projection is continuing automatically.');
      }else{
        setStatus(`${action} recorded.`);
      }
      await refresh();
      await selectJob(state.selectedJob?.id || a.job_id,a.id);
    }
    catch(e){setStatus(`${action} blocked: ${e.message}`);}
  }

  async function repairLearningThorPackage() {
    if(state.mode!=='live'){setStatus('Package repair requires the live ingest API.');return}
    if(!confirm('Verify and rebuild the split Learning Thor package from preserved ingest sources? No package state changes are made unless manifest count/path/hash/size verification passes.'))return;
    setStatus('Verifying preserved Learning Thor manifest, package summary, and raw_project archive…');
    try{
      const repaired=await post(API+'/package-repairs/learning-thor',{});
      const job=repaired.job||{};
      setStatus('Trusted Learning Thor package rebuilt as '+(job.source_name||job.id||'verified package')+'. Reconciling native projections…');
      const native=await post('/api/native-ingest/reconcile',{limit:0});
      const repairedCount=Number(native.repaired_core_complete||0);
      const remaining=Number(native.remaining_core_incomplete||0);
      setStatus('Split-package repair complete · trusted job '+(job.id||'created')+' · native repaired '+repairedCount+' · remaining incomplete '+remaining+'.');
      await refresh();
    }catch(e){
      setStatus('Split-package repair blocked: '+e.message);
    }
  }

  async function reanalyzeStaged() {
    if(state.mode!=='live'){setStatus('Staged reanalysis requires the live ingest API.');return}
    const jobId=state.selectedJob?.id||null;
    setStatus('Reanalyzing '+(jobId?'selected job '+jobId:'staged corpus')+' with current deterministic decoders…');
    try{
      const result=await post(API+'/reanalyze',{job_id:jobId,limit:0});
      const updated=Number(result.updated_count||0);
      const unchanged=Number(result.unchanged_count||0);
      const errors=(result.errors||[]).length;
      const candidates=(result.updated||[]).filter(x=>x.review_candidate_text_extracted).length;
      setStatus('Staged reanalysis complete · '+updated+' changed · '+unchanged+' unchanged · '+candidates+' new/changed document candidate(s) · '+errors+' error(s). Only changed artifacts are reprojected.');
      await new Promise(resolve=>setTimeout(resolve,350));
      await refresh();
    }catch(e){
      setStatus('Staged reanalysis failed: '+e.message);
    }
  }

  async function reconcileNative() {
    if(state.mode!=='live'){setStatus('Native reconciliation requires the live Master runtime.');return}
    setStatus('Reconciling every ingest artifact into native Evidence, Learning, Identity, Memory, and registry state…');
    try{
      const result=await post('/api/native-ingest/reconcile',{limit:0});
      const repaired=Number(result.repaired_core_complete||0);
      const remaining=Number(result.remaining_core_incomplete||0);
      const errors=(result.errors||[]).length;
      const attempts=Number(result.artifact_projection_attempts||0);
      const successes=Number(result.artifact_projection_successes||0);
      const failures=Number(result.artifact_projection_failures||errors);
      const label=result.ok && errors===0?'Native reconcile complete':'Native reconcile finished with errors';
      setStatus(label+' · attempted '+attempts+' · projected '+successes+' · failed '+failures+' · repaired '+repaired+' · remaining incomplete '+remaining+'.');
      await refresh();
    }catch(e){
      setStatus('Native reconcile failed: '+e.message);
    }
  }

  async function handoff(action) {
    const artifact=state.selectedArtifact;
    const promotion=currentPromotion();
    if(!artifact || state.mode!=='live' || !promotion?.adapter?.adapter_id)return;
    if(action==='dispatch' && !promotion.adapter.configured)return;
    const epoch=selectionEpoch;
    const jobId=state.selectedJob?.id;
    let status;
    try {
      const result=await post(`${API}/promotions/${encodeURIComponent(artifact.id)}/${action}`,{});
      const receipt=result.delivery?.receipt_id;
      status=action==='validate'?'Adapter validation request succeeded.':`Handoff result: ${result.delivery?.status||'see delivery history'}${receipt?` · receipt ${receipt}`:''}.`;
    } catch(e) {
      status=`${action} blocked: ${e.message}`;
    }
    if(epoch!==selectionEpoch || state.selectedJob?.id!==jobId)return;
    await selectArtifact(artifact.id);
    if(state.selectedArtifact?.id===artifact.id && state.selectedJob?.id===jobId){
      setStatus(status);
      await loadEvents(jobId);
    }
  }

  $('add-adapter').onclick=()=>openAdapterEditor(null);
  $('adapter-cancel').onclick=()=>closeAdapterEditor();
  $('adapter-save').onclick=()=>saveAdapter();
  $('adapter-disable').onclick=()=>disableAdapter();
  $('refresh').onclick=()=>refresh();
  $('workflow-active').onclick=()=>loadWorkflowView(false);
  $('workflow-history').onclick=()=>loadWorkflowView(true);
  $('workflow-more').onclick=()=>loadMoreWorkflow();
  $('reconcile-native').onclick=()=>reconcileNative();
  $('reanalyze-staged').onclick=()=>reanalyzeStaged();
  $('repair-learning-thor').onclick=()=>repairLearningThorPackage();
  $('preflight').onclick=()=>preflightDrop();
  $('scan').onclick=()=>startAsyncScan(null);
  $('approve').onclick=()=>review('approve'); $('reroute').onclick=()=>review('reroute'); $('reject').onclick=()=>review('reject');
  $('route-destination').onchange=()=>updateRoutingPreview();
  $('route-person').onchange=()=>updateRoutingPreview();
  $('route-save').onclick=()=>saveGuidedRouting(false);
  $('route-save-approve').onclick=()=>saveGuidedRouting(true);
  $('route-cancel').onclick=()=>closeRoutingEditor();
  $('validate').onclick=()=>handoff('validate'); $('dispatch').onclick=()=>handoff('dispatch');

  refresh();
})();
