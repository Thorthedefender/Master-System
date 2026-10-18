(() => {
  const $=id=>document.getElementById(id);
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let state={people:[],data:null,relationId:'',canonical:null};
  let canonicalRequestVersion=0;
  let relationalRequestVersion=0;
  const canonicalSchema='MSC-RELATIONAL-CANONICAL-DASHBOARD-1.0';
  const canonicalSourceSchema='LT-GE-DASHBOARD-SCHEMA-1.2';
  // Version-locked CAP-214 section order, mirrored from msc_canonical_dashboard_schema.json.
  const canonicalSectionIds=Object.freeze([
    "BOOT_STATUS",
    "PRE_ANALYTIC_BOOT_RECEIPT",
    "DAY_ROLLOVER_STATUS",
    "CURRENT_HEADS",
    "DATA_HORIZONS",
    "SYSTEM_HEALTH",
    "THOR_RUNTIME",
    "ELLIE_OBSERVABLE_CONTEXT",
    "SHARED_INTERFACE",
    "R_S_ACTION_SENSORS",
    "RELATIONSHIP_WALL",
    "DC_DIAGNOSTIC_AND_RC_CONTROLLER",
    "BOUNDARY_AND_GATES",
    "TEMPORAL_CONTEXT_AND_WINDOWS",
    "TRAJECTORY_DELTA_VELOCITY_ACCELERATION",
    "AFF_LOCAL_ESCALATION_AND_CONVERSATION_AFFORDANCE",
    "R_TRANSMISSION_METRICS",
    "SENSOR_WALL_COCALIBRATION",
    "CALIBRATION_LIVE_OVERLAY",
    "WEEKLY_GROWTH_OBJECTIVE",
    "SIRIUS_SUSTAINABILITY",
    "GROWTH_CANDIDATE_COMPETITION",
    "SELECTED_OBJECTIVE",
    "UNKNOWNS_AND_CONFIDENCE",
    "MORNING_OPERATING_BRIEF",
    "PERSISTENCE_RESULT",
    "WRITEBACK_VERIFICATION",
    "FINAL_RUN_RECEIPT"
  ]);
  // CAP-216 Current Heads has eight source-locked fields, never raw head values.
  const currentHeadIds=Object.freeze([
    "formal_eod_head","current_timeline_head","current_live_wall_head",
    "master_wall_overlay","weekly_goals_head","calibration_state_head",
    "simulator_head","action_calibration_head"
  ]);
  // CAP-217: source-aware horizon identities; inventory is explicitly not a timestamp.
  const dataHorizonIds=Object.freeze([
    "event_ledger_horizon","timeline_index_horizon","temporal_learning_horizon",
    "event_register_horizon","daily_state_date","runtime_state_date",
    "current_heads_date","observed_event_inventory"
  ]);
  // CAP-215 slot identities and order must match the source renderer.
  const morningBriefSlotIds=Object.freeze([
    "boot_status",
    "pre_analytic_boot_receipt",
    "day_rollover_status",
    "current_heads",
    "data_horizons",
    "system_health",
    "thor_runtime",
    "observable_evidence",
    "boundary_and_gates",
    "weekly_growth_objective",
    "target_language_word_of_day",
    "language_retention_credit",
    "vocabulary_weekly_state",
    "writeback_verification",
    "final_run_receipt"
  ]);

  async function req(url,options={}){
    const r=await fetch(url,{cache:'no-store',...options}); let p={}; try{p=await r.json()}catch(_){}
    if(!r.ok) throw new Error(p.detail||p.error||(r.status+' '+r.statusText)); return p;
  }
  const post=(url,body)=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  function setMode(t,tone='good'){$('mode').textContent=t;$('mode').className='pill '+tone}
  function personName(id){return state.people.find(p=>p.person_id===id)?.display_name||id||'—'}

  function renderPeople(){
    const opts=state.people.map(p=>'<option value="'+esc(p.person_id)+'">'+esc(p.display_name||p.person_id)+'</option>').join('');
    $('person-a').innerHTML='<option value="">Choose…</option>'+opts;
    $('person-b').innerHTML='<option value="">Choose…</option>'+opts;
  }

  function renderRelations(data){
    const relations=data.relations||[];
    $('relation').innerHTML='<option value="">All relations</option>'+relations.map(r=>
      '<option value="'+esc(r.relation_id)+'">'+esc(r.label||personName(r.person_a_id)+' ↔ '+personName(r.person_b_id))+'</option>'
    ).join('');
    $('relation').value=state.relationId;
  }

  function render(){
    const d=state.data||{}, s=d.summary||{};
    $('m-relations').textContent=s.relations??0;
    $('m-events').textContent=s.events??0;
    $('m-gates').textContent=s.gates??0;
    $('m-eod').textContent=s.eod_closes??0;

    const candidates=d.ingest_candidates||[];
    $('candidate-count').textContent=candidates.length+' PENDING';
    $('ingest-candidates').innerHTML=candidates.length?candidates.map(c=>{
      const p=c.payload||{};
      const replay=p.schema==='MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0';
      const role=replay?(p.replay_role||p.artifact_class||'Learning Thor replay'):(p.domain||'relational candidate');
      const date=replay?(p.event_date_from_path||'source date unavailable'):'';
      const binding=replay?(p.project_role_binding||{}):{};
      return '<div class="rel-item"><strong>'+esc(c.source_project||'Ingest')+' · '+esc(role)+'</strong>'+
        '<span>'+esc(c.relative_path||c.artifact_id)+'</span>'+
        '<small>'+esc(c.confidence)+' confidence · '+esc(date)+(replay?' · project '+(binding.bound?'bound':'not yet bound'):'')+'</small>'+
        '<small class="mono">'+esc(c.candidate_id)+' · '+esc(c.artifact_id)+'</small>'+
        '<div class="actions"><button class="btn primary" data-candidate-approve="'+esc(c.candidate_id)+'">Approve</button><button class="btn" data-candidate-reject="'+esc(c.candidate_id)+'">Reject</button></div></div>';
    }).join(''):'<div class="notice">No pending relational ingest candidates.</div>';
    document.querySelectorAll('[data-candidate-approve]').forEach(b=>b.onclick=()=>reviewCandidate(b.dataset.candidateApprove,'approve'));
    document.querySelectorAll('[data-candidate-reject]').forEach(b=>b.onclick=()=>reviewCandidate(b.dataset.candidateReject,'reject'));

    $('events').innerHTML=(d.events||[]).length?(d.events||[]).map(e=>
      '<div class="rel-item"><strong>'+esc(e.event_time)+' · '+esc(e.modality)+'</strong><span>'+esc(e.summary||'No summary')+'</span><small>'+esc(e.source_tier)+' · '+esc(e.channel||'no channel')+' · available '+esc(e.available_to_engine_at)+'</small><small class="mono">'+esc(e.source_kind)+' · '+esc(e.source_ref)+' · '+esc(e.evidence_unit_id)+'</small></div>'
    ).join(''):'<div class="notice">No relational evidence events in this scope.</div>';

    $('gates').innerHTML=(d.active_gates||[]).length?(d.active_gates||[]).map(g=>
      '<div class="rel-item '+esc(g.state)+'"><strong>'+esc(g.gate_key)+' · '+esc(g.state)+'</strong><span>'+esc(g.note||'No note')+'</span><small>'+esc(g.gate_type)+' · '+esc(g.direction)+' · consent required '+(g.consent_required?'yes':'no')+' · v'+esc(g.version)+'</small></div>'
    ).join(''):'<div class="notice">No active gates in this scope.</div>';

    $('process-states').innerHTML=(d.process_states||[]).length?(d.process_states||[]).map(p=>
      '<div class="rel-item"><strong>'+esc(p.state_key)+' · '+esc(p.state_value)+'</strong><span>'+esc(p.note||'')+'</span><small>'+esc(p.observability)+' · confidence '+esc(p.confidence)+' · v'+esc(p.version)+'</small></div>'
    ).join(''):'<div class="notice">No active process-state classifications in this scope.</div>';

    $('formal-states').innerHTML=(d.formal_states||[]).length?(d.formal_states||[]).map(f=>
      '<div class="rel-item"><strong>'+esc(f.domain)+' · '+esc(f.state_kind)+' · '+esc(f.state_value)+'</strong><span>'+esc(f.subject_scope)+'</span><small>'+esc(f.evidence_status)+' · confidence '+esc(f.confidence)+' · v'+esc(f.version)+'</small></div>'
    ).join(''):'<div class="notice">No formal/enactment state recorded in this scope.</div>';

    $('cutovers').innerHTML=(d.measurement_cutovers||[]).length?(d.measurement_cutovers||[]).map(x=>
      '<div class="rel-item"><strong>'+esc(x.from_architecture)+' → '+esc(x.to_architecture)+'</strong><span>'+esc(x.reason||'')+'</span><small>effective '+esc(x.effective_at)+' · source horizon '+esc(x.source_horizon)+' · frozen history rewritten '+(x.historical_snapshots_rewritten?'yes':'no')+'</small></div>'
    ).join(''):'<div class="notice">No measurement-architecture cutovers recorded in this scope.</div>';

    $('snapshots').innerHTML=(d.snapshots||[]).length?(d.snapshots||[]).map(x=>
      '<div class="rel-item"><strong>'+esc(x.snapshot_kind)+' · '+esc(x.as_of_time)+'</strong><span>'+esc(x.note||'')+'</span><small>'+esc(x.snapshot_id)+' · '+(x.immutable?'immutable':'mutable working snapshot')+'</small></div>'
    ).join(''):'<div class="notice">No state snapshots yet.</div>';

    $('forecasts').innerHTML=(d.forecasts||[]).length?(d.forecasts||[]).map(f=>
      '<div class="rel-item"><strong>'+esc(f.status)+' · cutoff '+esc(f.evidence_cutoff)+'</strong><span class="mono">'+esc(JSON.stringify(f.claims||{}))+'</span><small>confidence '+esc(f.confidence)+' · error '+esc(f.error_score??'unresolved')+' · frozen '+(f.frozen?'yes':'no')+'</small></div>'
    ).join(''):'<div class="notice">No frozen forecasts yet.</div>';

    const coords=d.coordinate_schema||{};
    $('coordinates').innerHTML=Object.entries(coords).map(([key,v])=>
      '<div class="coord"><strong>'+esc(key)+' · '+esc(v.label)+'</strong><span>'+esc(v.scale)+'</span><small>'+esc((v.coordinates||[]).join(' · '))+'</small></div>'
    ).join('');
  }

  // CAP-214: show all source-schema sections without fabricating per-panel output.
  // The server enforces relation scope and returns only read-only source metadata.
  function canonicalFieldLine(field){
    // Field audit is an availability report, never a raw source-value viewer.
    const availability=field.source_present===true?
      ' · source value available (content not rendered)':' · source not present';
    return '<div class="canonical-record"><strong>'+esc(field.field_id)+'</strong><span>'+esc(field.status)+availability+'</span></div>';
  }

  // Every displayed canonical source is a read-only reference, not promoted evidence.
  function validCanonicalSources(items){
    return Array.isArray(items) && items.every(source=>source &&
      typeof source==='object' && !Array.isArray(source) &&
      typeof source.source_key==='string' && source.source_key.length>0 &&
      source.source_tier==='READ_ONLY_SOURCE_REFERENCE' &&
      source.promoted_to_evidence===false &&
      (source.record_count===null ||
        (Number.isSafeInteger(source.record_count) && source.record_count>=0)));
  }

  // CAP-216: preserve eight independent head slots without publishing head contents.
  function renderCurrentHeads(){
    const pane=$('current-heads-fields'), notice=$('current-heads-status');
    const contract=state.canonical, sections=contract?.sections;
    const section=Array.isArray(sections)?sections[3]:null, panel=section?.panel_output;
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scoped=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const validAuthority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_evidence','mutates_live_or_master_wall','mutates_consent_or_gates',
        'promotes_calibration','fabricates_head_or_receipt'].every(k=>a[k]===false);
    const validSlot=(slot,i)=>{
      if(!slot || typeof slot!=='object' || Array.isArray(slot) ||
         slot.field_id!==currentHeadIds[i])return false;
      const present=slot.source_present===true, expected=contract.relation_id===null?'NO_OP':
        present?'PARTIAL':'UNKNOWN';
      return (slot.status===expected || (present && slot.status==='NO_OP')) &&
        slot.source_present===present &&
        slot.source_key===(present?'current_heads':null) &&
        slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
        slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
        (contract.relation_id!==null || !present) &&
        (slot.record_count===null || (present && Number.isSafeInteger(slot.record_count) &&
          slot.record_count>=0)) &&
        slot.value===null && slot.promoted_to_evidence===false &&
        slot.completeness_verified===false;
    };
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(sections) || sections.length!==28 ||
       sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scoped || !section || section.status!==panel?.status ||
       !panel || panel.schema!=='MSC-RELATIONAL-CURRENT-HEADS-PANEL-1.0' ||
       panel.source_capability!=='CAP-216' || panel.relation_id!==contract.relation_id ||
       panel.scope!==contract.scope || panel.slot_count!==8 ||
       !Array.isArray(panel.slots) || panel.slots.length!==8 ||
       !panel.slots.every(validSlot) ||
       !panel.slot_status_counts || typeof panel.slot_status_counts!=='object' ||
       Array.isArray(panel.slot_status_counts) ||
       !statuses.every(k=>Number.isInteger(panel.slot_status_counts[k]) &&
         panel.slot_status_counts[k]===panel.slots.filter(x=>x.status===k).length) ||
       panel.status!==(panel.relation_id===null?'NO_OP':
         panel.slot_status_counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       panel.domain_parity_verified!==false || panel.full_run_passed!==false ||
       !validAuthority(panel.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Current Heads unavailable or incomplete; no head inferred.</div>';
      notice.textContent='UNVERIFIED · source-contract head projection unavailable';
      $('current-heads-audit').textContent='CAP-216 · source head availability, accuracy, and writeback not verified.';
      return;
    }
    const counts=panel.slot_status_counts;
    notice.textContent='Relation: '+(panel.relation_id||'unbound · catalog only')+
      ' · '+panel.status+' · '+counts.PARTIAL+' partial · '+counts.UNKNOWN+' unknown · '+
      counts.NO_OP+' no-op · no full-run verification';
    pane.innerHTML=panel.slots.map(slot=>
      '<div class="canonical-record"><strong>'+esc(slot.field_id)+'</strong>'+
      '<span>'+esc(slot.status)+' · '+(slot.source_present?
        'bounded source reference (head content hidden)':'no source head verified')+'</span></div>'
    ).join('');
    $('current-heads-audit').textContent=
      'CAP-216 · GE_Dashboard_Schema.json · read-only source availability; '+
      'current-head correctness, source-run parity, promotion and writeback not verified.';
  }

  // CAP-217: source availability is not proof that a data horizon was verified.
  function renderDataHorizons(){
    const pane=$('data-horizons-fields'), notice=$('data-horizons-status');
    const contract=state.canonical, sections=contract?.sections;
    const section=Array.isArray(sections)?sections[4]:null, panel=section?.panel_output;
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const validAuthority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_evidence','mutates_runtime_or_history','mutates_live_or_master_wall',
        'mutates_consent_or_gates','fabricates_horizon_or_receipt'].every(k=>a[k]===false);
    const validSlot=(slot,i)=>{
      if(!slot || typeof slot!=='object' || Array.isArray(slot) ||
         slot.field_id!==dataHorizonIds[i])return false;
      const present=slot.source_present===true;
      const expectedKey=i===7?'events':'data_horizons';
      const expectedStatus=contract.relation_id===null?'NO_OP':present?'PARTIAL':'UNKNOWN';
      return (slot.status===expectedStatus || (present && slot.status==='NO_OP')) &&
        slot.source_present===present &&
        slot.source_key===(present?expectedKey:null) &&
        slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
        slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
        (contract.relation_id!==null || !present) &&
        (slot.record_count===null || (present && Number.isSafeInteger(slot.record_count) &&
          slot.record_count>=0)) && slot.value===null &&
        slot.promoted_to_evidence===false && slot.completeness_verified===false;
    };
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(sections) || sections.length!==28 ||
       sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope || !section || section.status!==panel?.status ||
       !panel || panel.schema!=='MSC-RELATIONAL-DATA-HORIZONS-PANEL-1.0' ||
       panel.source_capability!=='CAP-217' || panel.relation_id!==contract.relation_id ||
       panel.scope!==contract.scope || panel.slot_count!==8 ||
       !Array.isArray(panel.slots) || panel.slots.length!==8 ||
       !panel.slots.every(validSlot) ||
       !panel.slot_status_counts || typeof panel.slot_status_counts!=='object' ||
       Array.isArray(panel.slot_status_counts) ||
       !statuses.every(k=>Number.isInteger(panel.slot_status_counts[k]) &&
         panel.slot_status_counts[k]===panel.slots.filter(x=>x.status===k).length) ||
       panel.status!==(panel.relation_id===null?'NO_OP':
         panel.slot_status_counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       panel.domain_parity_verified!==false || panel.full_run_passed!==false ||
       typeof panel.data_horizons_source_found!=='boolean' ||
       typeof panel.event_inventory_source_found!=='boolean' ||
       panel.event_inventory_source_found!==panel.slots?.[7]?.source_present ||
       !validAuthority(panel.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Data Horizons unavailable or incomplete; no horizon inferred.</div>';
      notice.textContent='UNVERIFIED · source-contract horizon projection unavailable';
      $('data-horizons-audit').textContent='CAP-217 · no source-run, horizon accuracy or writeback verified.';
      return;
    }
    const counts=panel.slot_status_counts;
    notice.textContent='Relation: '+(panel.relation_id||'unbound · catalog only')+
      ' · '+panel.status+' · '+counts.PARTIAL+' partial · '+counts.UNKNOWN+' unknown · '+
      counts.NO_OP+' no-op · no full-run verification';
    pane.innerHTML=panel.slots.map(slot=>
      '<div class="canonical-record"><strong>'+esc(slot.field_id)+'</strong>'+
      '<span>'+esc(slot.status)+' · '+(slot.source_present?
        'bounded source reference (horizon value hidden)':'no source horizon verified')+
      (slot.field_id==='observed_event_inventory'?' · inventory is not a horizon':'')+
      '</span></div>'
    ).join('');
    $('data-horizons-audit').textContent=
      'CAP-217 · GE_Dashboard_Schema.json · read-only source availability; '+
      'timestamp correctness, event horizon parity and writeback not verified.';
  }

  // CAP-218: health source availability is not a passing health or runtime check.
  function renderSystemHealth(){
    const pane=$('system-health-fields'), notice=$('system-health-status');
    const contract=state.canonical, sections=contract?.sections;
    const section=Array.isArray(sections)?sections[5]:null, panel=section?.panel_output;
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_health_or_runtime','mutates_evidence','mutates_live_or_master_wall',
        'mutates_consent_or_gates','fabricates_health_status_or_receipt'].every(k=>a[k]===false);
    const slot=panel?.slots?.[0], present=slot?.source_present===true;
    const slotStatus=contract?.relation_id===null?'NO_OP':present?'PARTIAL':'UNKNOWN';
    const validSlot=slot && typeof slot==='object' && !Array.isArray(slot) &&
      slot.field_id==='system_health' &&
      (slot.status===slotStatus || (present && slot.status==='NO_OP')) &&
      slot.source_present===present && slot.source_key===(present?'system_health':null) &&
      slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
      slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
      (contract?.relation_id!==null || !present) &&
      (slot.record_count===null || (present && Number.isSafeInteger(slot.record_count) &&
        slot.record_count>=0)) &&
      slot.value===null && slot.promoted_to_evidence===false &&
      slot.completeness_verified===false;
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(sections) || sections.length!==28 ||
       sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope || !section || section.status!==panel?.status ||
       !panel || panel.schema!=='MSC-RELATIONAL-SYSTEM-HEALTH-PANEL-1.0' ||
       panel.source_capability!=='CAP-218' || panel.relation_id!==contract.relation_id ||
       panel.scope!==contract.scope || panel.slot_count!==1 ||
       !Array.isArray(panel.slots) || panel.slots.length!==1 || !validSlot ||
       !panel.slot_status_counts || typeof panel.slot_status_counts!=='object' ||
       Array.isArray(panel.slot_status_counts) ||
       !statuses.every(k=>Number.isInteger(panel.slot_status_counts[k]) &&
         panel.slot_status_counts[k]===panel.slots.filter(x=>x.status===k).length) ||
       panel.status!==(panel.relation_id===null?'NO_OP':
         panel.slot_status_counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       panel.system_health_source_found!==present ||
       panel.health_checks_passed!==null || panel.source_health_report_verified!==false ||
       panel.domain_parity_verified!==false || panel.full_run_passed!==false ||
       !authority(panel.authority)){
      pane.innerHTML='<div class="notice canonical-empty">System Health unavailable or incomplete; no health status inferred.</div>';
      notice.textContent='UNVERIFIED · source-contract health projection unavailable';
      $('system-health-audit').textContent='CAP-218 · source health status, checks, and writeback unverified.';
      return;
    }
    const counts=panel.slot_status_counts;
    notice.textContent='Relation: '+(panel.relation_id||'unbound · catalog only')+
      ' · '+panel.status+' · '+counts.PARTIAL+' sourced/partial · '+
      counts.UNKNOWN+' unknown · '+counts.NO_OP+' no-op · no health-check PASS verified';
    pane.innerHTML='<div class="canonical-record"><strong>system_health</strong><span>'+
      esc(slot.status)+' · '+(present?'bounded health source (contents hidden)':
        'no verified health source')+'</span></div>';
    $('system-health-audit').textContent=
      'CAP-218 · GE_Dashboard_Schema.json · read-only source availability; '+
      'health checks, freshness, domain parity, execution and writeback not verified.';
  }

  // CAP-219: bounded source availability, never proof that Thor ran or is regulated.
  function renderThorRuntime(){
    const pane=$('thor-runtime-fields'), notice=$('thor-runtime-status');
    const contract=state.canonical, sections=contract?.sections;
    const section=Array.isArray(sections)?sections[6]:null, panel=section?.panel_output;
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_thor_or_runtime','mutates_evidence','mutates_live_or_master_wall',
        'mutates_consent_or_gates','executes_growth_or_behavior',
        'fabricates_thor_state_or_receipt'].every(k=>a[k]===false);
    const slot=panel?.slots?.[0], present=slot?.source_present===true;
    const slotStatus=contract?.relation_id===null?'NO_OP':present?'PARTIAL':'UNKNOWN';
    const validSlot=slot && typeof slot==='object' && !Array.isArray(slot) &&
      slot.field_id==='thor_runtime' &&
      (slot.status===slotStatus || (present && slot.status==='NO_OP')) &&
      slot.source_present===present && slot.source_key===(present?'thor_runtime':null) &&
      slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
      slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
      (contract?.relation_id!==null || !present) &&
      (slot.record_count===null || (present && Number.isSafeInteger(slot.record_count) &&
        slot.record_count>=0)) &&
      slot.value===null && slot.promoted_to_evidence===false &&
      slot.completeness_verified===false;
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(sections) || sections.length!==28 ||
       sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope || !section || section.status!==panel?.status ||
       !panel || panel.schema!=='MSC-RELATIONAL-THOR-RUNTIME-PANEL-1.0' ||
       panel.source_capability!=='CAP-219' || panel.relation_id!==contract.relation_id ||
       panel.scope!==contract.scope || panel.slot_count!==1 ||
       !Array.isArray(panel.slots) || panel.slots.length!==1 || !validSlot ||
       !panel.slot_status_counts || typeof panel.slot_status_counts!=='object' ||
       Array.isArray(panel.slot_status_counts) ||
       !statuses.every(k=>Number.isInteger(panel.slot_status_counts[k]) &&
         panel.slot_status_counts[k]===panel.slots.filter(x=>x.status===k).length) ||
       panel.status!==(panel.relation_id===null?'NO_OP':
         panel.slot_status_counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       panel.thor_runtime_source_found!==present ||
       panel.source_runtime_receipt_verified!==false || panel.thor_state_verified!==false ||
       panel.domain_parity_verified!==false || panel.full_run_passed!==false ||
       !authority(panel.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Thor Runtime unavailable or incomplete; no state inferred.</div>';
      notice.textContent='UNVERIFIED · source-contract Thor runtime unavailable';
      $('thor-runtime-audit').textContent='CAP-219 · runtime state, receipt and writeback not verified.';
      return;
    }
    const counts=panel.slot_status_counts;
    notice.textContent='Relation: '+(panel.relation_id||'unbound · catalog only')+
      ' · '+panel.status+' · '+counts.PARTIAL+' sourced/partial · '+
      counts.UNKNOWN+' unknown · '+counts.NO_OP+' no-op · execution not verified';
    pane.innerHTML='<div class="canonical-record"><strong>thor_runtime</strong><span>'+
      esc(slot.status)+' · '+(present?'bounded source reference (raw Thor state hidden)':
        'no source runtime verified')+'</span></div>';
    $('thor-runtime-audit').textContent=
      'CAP-219 · GE_Dashboard_Schema.json · read-only availability; '+
      'Thor runtime execution, state parity, consent and writeback remain unverified.';
  }

  // CAP-220: observable counterpart source availability, not private mental state.
  function renderObservableCounterpart(){
    const pane=$('observable-counterpart-fields'), notice=$('observable-counterpart-status');
    const contract=state.canonical, sections=contract?.sections;
    const section=Array.isArray(sections)?sections[7]:null, panel=section?.panel_output;
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_counterpart_or_runtime','mutates_evidence','mutates_live_or_master_wall',
       'mutates_consent_or_gates','infers_private_state_or_intent',
       'conflates_person_or_role_aliases','fabricates_observation_or_receipt'].every(k=>a[k]===false);
    const slot=panel?.slots?.[0], present=slot?.source_present===true;
    const slotStatus=contract?.relation_id===null?'NO_OP':present?'PARTIAL':'UNKNOWN';
    const validSlot=slot && typeof slot==='object' && !Array.isArray(slot) &&
      slot.field_id==='counterpart_observable_context' &&
      (slot.status===slotStatus || (present && slot.status==='NO_OP')) &&
      slot.source_key===(present?'counterpart_observable_context':null) &&
      slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
      slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
      (contract?.relation_id!==null || !present) &&
      (slot.record_count===null || (present && Number.isSafeInteger(slot.record_count) &&
        slot.record_count>=0)) &&
      slot.value===null && slot.promoted_to_evidence===false &&
      slot.completeness_verified===false;
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(sections) || sections.length!==28 ||
       sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope || !section || section.section_id!=='ELLIE_OBSERVABLE_CONTEXT' ||
       section.status!==panel?.status ||
       !panel || panel.schema!=='MSC-RELATIONAL-OBSERVABLE-COUNTERPART-PANEL-1.0' ||
       panel.source_capability!=='CAP-220' || panel.audit_unit!=='LT-AUDIT-MIG-220' ||
       panel.relation_id!==contract.relation_id || panel.scope!==contract.scope ||
       panel.slot_count!==1 || !Array.isArray(panel.slots) || panel.slots.length!==1 || !validSlot ||
       !panel.slot_status_counts || typeof panel.slot_status_counts!=='object' ||
       Array.isArray(panel.slot_status_counts) ||
       !statuses.every(k=>Number.isInteger(panel.slot_status_counts[k]) &&
         panel.slot_status_counts[k]===panel.slots.filter(x=>x.status===k).length) ||
       panel.status!==(panel.relation_id===null?'NO_OP':
         panel.slot_status_counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       panel.counterpart_observable_source_found!==present ||
       panel.direct_observation_verified!==false || panel.counterpart_private_state_verified!==false ||
       panel.identity_binding_verified!==false || panel.consent_or_intent_verified!==false ||
       panel.domain_parity_verified!==false || panel.full_run_passed!==false ||
       !authority(panel.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Observable counterpart context unavailable or incomplete. No private state inferred.</div>';
      notice.textContent='UNVERIFIED · source-contract counterpart projection unavailable';
      $('observable-counterpart-audit').textContent='CAP-220 · source, identity, consent and observation unverified.';
      return;
    }
    const counts=panel.slot_status_counts;
    notice.textContent='Relation: '+(panel.relation_id||'unbound · catalog only')+
      ' · '+panel.status+' · '+counts.PARTIAL+' sourced/partial · '+
      counts.UNKNOWN+' unknown · '+counts.NO_OP+' no-op · no private-state inference';
    pane.innerHTML='<div class="canonical-record"><strong>counterpart_observable_context</strong><span>'+
      esc(slot.status)+' · '+(present?'bounded observable source reference (contents hidden)':
      'no verified observable counterpart source')+'</span></div>';
    $('observable-counterpart-audit').textContent=
      'CAP-220 · GE_Dashboard_Schema.json · read-only availability; direct observation, identity, intent, consent, source parity and writeback remain unverified.';
  }

  // CAP-221: wall/snapshot inventory is not verified relational state.
  function renderRelationshipWall(){
    const pane=$('relationship-wall-fields'), notice=$('relationship-wall-status');
    const contract=state.canonical, sections=contract?.sections;
    const section=Array.isArray(sections)?sections[10]:null, panel=section?.panel_output;
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const sourceKeys=['relationship_wall','snapshots'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_relational_wall_or_snapshots','mutates_evidence','mutates_consent_or_gates',
       'executes_wall_calibration_or_replay','infers_counterpart_private_state',
       'fabricates_measurement_or_receipt'].every(k=>a[k]===false);
    const validSlot=(slot,key)=>{
      if(!slot || typeof slot!=='object' || Array.isArray(slot) ||
         typeof slot.source_present!=='boolean')return false;
      const present=slot.source_present;
      const expectedStatus=contract?.relation_id===null?'NO_OP':
        !present?'UNKNOWN':slot.record_count===0?'NO_OP':'PARTIAL';
      return slot.field_id===key && slot.status===expectedStatus &&
        slot.source_key===(present?key:null) &&
        slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
        slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
        (contract?.relation_id!==null || !present) &&
        (present ? Number.isSafeInteger(slot.record_count) && slot.record_count>=0 :
          slot.record_count===null) &&
        slot.value===null && slot.promoted_to_evidence===false &&
        slot.completeness_verified===false;
    };
    const validSlots=Array.isArray(panel?.slots) && panel.slots.length===2 &&
      sourceKeys.every((key,i)=>validSlot(panel.slots[i],key));
    const counts=panel?.slot_status_counts;
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(sections) || sections.length!==28 ||
       sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope || !section || section.section_id!=='RELATIONSHIP_WALL' ||
       section.status!==panel?.status ||
       !panel || panel.schema!=='MSC-RELATIONAL-RELATIONSHIP-WALL-PANEL-1.0' ||
       panel.source_capability!=='CAP-221' || panel.audit_unit!=='LT-AUDIT-MIG-221' ||
       panel.relation_id!==contract.relation_id || panel.scope!==contract.scope ||
       panel.slot_count!==2 || !validSlots ||
       !counts || typeof counts!=='object' || Array.isArray(counts) ||
       !statuses.every(k=>Number.isInteger(counts[k]) &&
         counts[k]===panel.slots.filter(x=>x.status===k).length) ||
       panel.status!==(panel.relation_id===null?'NO_OP':counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       panel.relationship_wall_source_found!==panel.slots[0].source_present ||
       panel.snapshot_inventory_source_found!==panel.slots[1].source_present ||
       panel.wall_values_verified!==false || panel.snapshot_currentness_verified!==false ||
       panel.r_s_band_parity_verified!==false || panel.calibration_verified!==false ||
       panel.domain_parity_verified!==false || panel.full_run_passed!==false ||
       !authority(panel.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Relationship Wall unavailable or incomplete. No state inferred.</div>';
      notice.textContent='UNVERIFIED · source-contract wall projection unavailable';
      $('relationship-wall-audit').textContent='CAP-221 · wall measurement, snapshot parity and writeback not verified.';
      return;
    }
    notice.textContent='Relation: '+esc(panel.relation_id||'unbound · catalog only')+
      ' · '+panel.status+' · '+counts.PARTIAL+' sourced/partial · '+
      counts.UNKNOWN+' unknown · '+counts.NO_OP+' no-op · no live wall verified';
    pane.innerHTML=panel.slots.map(slot=>
      '<div class="canonical-record"><strong>'+esc(slot.field_id)+'</strong><span>'+
      esc(slot.status)+' · '+(slot.source_present?
        'relation-scoped source inventory (contents hidden)':'no verified source')+
      ' · not a certified live R/S measurement</span></div>'
    ).join('');
    $('relationship-wall-audit').textContent=
      'CAP-221 · GE_Dashboard_Schema.json · source inventory only; wall values, R/S band parity, snapshot currentness, calibration, consent and writeback remain unverified.';
  }

  // CAP-222: source inventory cannot grant consent or pass a hard boundary.
  function renderBoundaryGate(){
    const pane=$('boundary-gate-fields'), notice=$('boundary-gate-status');
    const contract=state.canonical, sections=contract?.sections;
    const section=Array.isArray(sections)?sections[12]:null, panel=section?.panel_output;
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_gate_or_boundary_state','mutates_consent_or_identity',
       'mutates_evidence_or_relational_wall','executes_gate_evaluations',
       'overrides_hard_boundary_or_consent','fabricates_clearance_or_receipt']
       .every(k=>a[k]===false);
    const slot=panel?.slots?.[0], present=slot?.source_present===true;
    const expectedStatus=contract?.relation_id===null?'NO_OP':
      !present?'UNKNOWN':slot?.record_count===0?'NO_OP':'PARTIAL';
    const validSlot=slot && typeof slot==='object' && !Array.isArray(slot) &&
      typeof slot.source_present==='boolean' &&
      slot.field_id==='active_gates' && slot.status===expectedStatus &&
      slot.source_key===(present?'active_gates':null) &&
      slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
      slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
      (contract?.relation_id!==null || !present) &&
      (present ? Number.isSafeInteger(slot.record_count) && slot.record_count>=0 :
        slot.record_count===null) &&
      slot.value===null && slot.promoted_to_evidence===false &&
      slot.completeness_verified===false;
    const counts=panel?.slot_status_counts;
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(sections) || sections.length!==28 ||
       sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope || !section || section.section_id!=='BOUNDARY_AND_GATES' ||
       section.status!==panel?.status ||
       !panel || panel.schema!=='MSC-RELATIONAL-BOUNDARY-GATE-PANEL-1.0' ||
       panel.source_capability!=='CAP-222' || panel.audit_unit!=='LT-AUDIT-MIG-222' ||
       panel.relation_id!==contract.relation_id || panel.scope!==contract.scope ||
       panel.slot_count!==1 || !Array.isArray(panel.slots) || panel.slots.length!==1 ||
       !validSlot ||
       !counts || typeof counts!=='object' || Array.isArray(counts) ||
       !statuses.every(k=>Number.isInteger(counts[k]) &&
         counts[k]===panel.slots.filter(x=>x.status===k).length) ||
       panel.status!==(panel.relation_id===null?'NO_OP':
         counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       panel.gate_source_found!==present ||
       typeof panel.all_gate_entries_relation_verified!=='boolean' ||
       panel.effective_gate_state_verified!==false || panel.consent_verified!==false ||
       panel.boundary_registry_readback_verified!==false ||
       panel.gate_authority_verified!==false || panel.domain_parity_verified!==false ||
       panel.full_run_passed!==false || !authority(panel.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Boundary/Gate projection unavailable or incomplete. No gate clearance inferred.</div>';
      notice.textContent='UNVERIFIED · boundary and gate source contract unavailable';
      $('boundary-gate-audit').textContent='CAP-222 · registry authority, consent and gate decisions not verified.';
      return;
    }
    notice.textContent='Relation: '+esc(panel.relation_id||'unbound · catalog only')+
      ' · '+panel.status+' · '+counts.PARTIAL+' sourced/partial · '+
      counts.UNKNOWN+' unknown · '+counts.NO_OP+' no-op · consent and gate state unverified';
    pane.innerHTML='<div class="canonical-record"><strong>active_gates</strong><span>'+
      esc(slot.status)+' · '+(present?'bounded gate source inventory (contents hidden)':
      'no verified gate source')+' · never a permission or clearance</span></div>';
    $('boundary-gate-audit').textContent=
      'CAP-222 · GE_Dashboard_Schema.json · read-only source inventory; hard boundaries, consent, native registry readback, effective gate decisions, parity and writeback remain unverified.';
  }

  // CAP-223: a temporal source reference is not a validated timestamp/window.
  function renderTemporalContext(){
    const pane=$('temporal-context-fields'), notice=$('temporal-context-status');
    const contract=state.canonical, sections=contract?.sections;
    const section=Array.isArray(sections)?sections[13]:null, panel=section?.panel_output;
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_temporal_history_or_runtime','mutates_evidence_or_timestamps',
       'mutates_relational_wall_or_calibration','mutates_consent_or_gates',
       'runs_temporal_engine_or_censoring','fabricates_time_window_or_receipt']
       .every(k=>a[k]===false);
    const slot=panel?.slots?.[0], present=slot?.source_present===true;
    const expectedStatus=contract?.relation_id===null?'NO_OP':
      !present?'UNKNOWN':slot?.record_count===0?'NO_OP':'PARTIAL';
    const validSlot=slot && typeof slot==='object' && !Array.isArray(slot) &&
      typeof slot.source_present==='boolean' &&
      slot.field_id==='temporal_context_and_windows' && slot.status===expectedStatus &&
      slot.source_key===(present?'temporal_context_and_windows':null) &&
      slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
      slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
      (contract?.relation_id!==null || !present) &&
      (present ? Number.isSafeInteger(slot.record_count) && slot.record_count>=0 :
        slot.record_count===null) &&
      slot.record_count_kind===(present?'TOP_LEVEL_SOURCE_KEYS':null) &&
      slot.value===null && slot.promoted_to_evidence===false &&
      slot.completeness_verified===false;
    const counts=panel?.slot_status_counts;
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(sections) || sections.length!==28 ||
       sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope || !section || section.section_id!=='TEMPORAL_CONTEXT_AND_WINDOWS' ||
       section.status!==panel?.status ||
       !panel || panel.schema!=='MSC-RELATIONAL-TEMPORAL-CONTEXT-PANEL-1.0' ||
       panel.source_capability!=='CAP-223' || panel.audit_unit!=='LT-AUDIT-MIG-223' ||
       panel.relation_id!==contract.relation_id || panel.scope!==contract.scope ||
       panel.slot_count!==1 || !Array.isArray(panel.slots) || panel.slots.length!==1 ||
       !validSlot ||
       !counts || typeof counts!=='object' || Array.isArray(counts) ||
       !statuses.every(k=>Number.isInteger(counts[k]) &&
         counts[k]===panel.slots.filter(x=>x.status===k).length) ||
       panel.status!==(panel.relation_id===null?'NO_OP':
         counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       panel.temporal_source_found!==present ||
       typeof panel.source_relation_id_verified!=='boolean' ||
       panel.source_timestamps_verified!==false ||
       panel.availability_windows_verified!==false ||
       panel.timezone_alignment_verified!==false ||
       panel.cross_day_censoring_verified!==false ||
       panel.live_recency_verified!==false || panel.domain_parity_verified!==false ||
       panel.full_run_passed!==false || !authority(panel.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Temporal Context unavailable or incomplete; no clock or window claims inferred.</div>';
      notice.textContent='UNVERIFIED · temporal source contract unavailable';
      $('temporal-context-audit').textContent='CAP-223 · source timing, window, clock and runtime parity unverified.';
      return;
    }
    notice.textContent='Relation: '+esc(panel.relation_id||'unbound · catalog only')+
      ' · '+panel.status+' · '+counts.PARTIAL+' sourced/partial · '+
      counts.UNKNOWN+' unknown · '+counts.NO_OP+' no-op · timing not validated';
    pane.innerHTML='<div class="canonical-record"><strong>temporal_context_and_windows</strong><span>'+
      esc(slot.status)+' · '+(present?'bounded temporal source keys (contents hidden)':
      'no verified temporal context source')+' · no validated timestamps or windows</span></div>';
    $('temporal-context-audit').textContent=
      'CAP-223 · GE_Dashboard_Schema.json · source-only availability; event times, availability windows, timezone alignment, cross-day censoring, freshness and writeback remain unverified.';
  }

  // CAP-224: a source reference cannot certify trajectory derivatives.
  function renderTrajectory(){
    const pane=$('trajectory-fields'), notice=$('trajectory-status');
    const contract=state.canonical, sections=contract?.sections;
    const section=Array.isArray(sections)?sections[13]:null, panel=section?.panel_output;
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_trajectory_or_historical_state','mutates_evidence_or_observations',
       'mutates_relational_wall_or_calibration','mutates_consent_or_gates',
       'runs_trajectory_engine','fabricates_trajectory_or_receipt']
       .every(k=>a[k]===false);
    const slot=panel?.slots?.[0], present=slot?.source_present===true;
    const expectedStatus=contract?.relation_id===null?'NO_OP':
      !present?'UNKNOWN':slot?.record_count===0?'NO_OP':'PARTIAL';
    const validSlot=slot && typeof slot==='object' && !Array.isArray(slot) &&
      typeof slot.source_present==='boolean' &&
      slot.field_id==='trajectory_delta_velocity_acceleration' && slot.status===expectedStatus &&
      slot.source_key===(present?'trajectory_delta_velocity_acceleration':null) &&
      slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
      slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
      (contract?.relation_id!==null || !present) &&
      (present ? Number.isSafeInteger(slot.record_count) && slot.record_count>=0 :
        slot.record_count===null) &&
      slot.record_count_kind===(present?'TOP_LEVEL_SOURCE_KEYS':null) &&
      slot.value===null && slot.promoted_to_evidence===false &&
      slot.completeness_verified===false;
    const counts=panel?.slot_status_counts;
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(sections) || sections.length!==28 ||
       sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope || !section || section.section_id!=='TRAJECTORY_DELTA_VELOCITY_ACCELERATION' ||
       section.status!==panel?.status ||
       !panel || panel.schema!=='MSC-RELATIONAL-TRAJECTORY-PANEL-1.0' ||
       panel.source_capability!=='CAP-224' || panel.audit_unit!=='LT-AUDIT-MIG-224' ||
       panel.relation_id!==contract.relation_id || panel.scope!==contract.scope ||
       panel.slot_count!==1 || !Array.isArray(panel.slots) || panel.slots.length!==1 ||
       !validSlot ||
       !counts || typeof counts!=='object' || Array.isArray(counts) ||
       !statuses.every(k=>Number.isInteger(counts[k]) &&
         counts[k]===panel.slots.filter(x=>x.status===k).length) ||
       panel.status!==(panel.relation_id===null?'NO_OP':
         counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       panel.trajectory_source_found!==present ||
       typeof panel.source_relation_id_verified!=='boolean' ||
       panel.delta_verified!==false ||
       panel.velocity_verified!==false ||
       panel.acceleration_verified!==false ||
       panel.baseline_timebase_verified!==false ||
       panel.historical_live_separation_verified!==false || panel.gate_and_consent_verified!==false || panel.domain_parity_verified!==false ||
       panel.full_run_passed!==false || !authority(panel.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Trajectory unavailable or incomplete; no derivative or baseline claims inferred.</div>';
      notice.textContent='UNVERIFIED · trajectory source contract unavailable';
      $('trajectory-audit').textContent='CAP-224 · source timing, window, clock and runtime parity unverified.';
      return;
    }
    notice.textContent='Relation: '+esc(panel.relation_id||'unbound · catalog only')+
      ' · '+panel.status+' · '+counts.PARTIAL+' sourced/partial · '+
      counts.UNKNOWN+' unknown · '+counts.NO_OP+' no-op · timing not validated';
    pane.innerHTML='<div class="canonical-record"><strong>trajectory_delta_velocity_acceleration</strong><span>'+
      esc(slot.status)+' · '+(present?'bounded trajectory source keys (contents hidden)':
      'no verified trajectory context source')+' · no computed delta, velocity or acceleration</span></div>';
    $('trajectory-audit').textContent=
      'CAP-224 · GE_Dashboard_Schema.json · source-only availability; event times, availability windows, timezone alignment, cross-day censoring, freshness and writeback remain unverified.';
  }

  // CAP-225: calibration source presence cannot promote a profile or floor.
  function renderCalibrationOverlay(){
    const pane=$('calibration-overlay-fields'), notice=$('calibration-overlay-status');
    const contract=state.canonical, sections=contract?.sections;
    const section=Array.isArray(sections)?sections[18]:null, panel=section?.panel_output;
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_calibration_profiles_or_floors','mutates_relational_wall_or_live_state',
       'mutates_evidence_or_source_lineage','mutates_consent_or_gates',
       'runs_calibration_or_promotion','fabricates_calibration_receipt']
        .every(k=>a[k]===false);
    const slot=panel?.slots?.[0], present=slot?.source_present===true;
    const expectedStatus=contract?.relation_id===null?'NO_OP':
      !present?'UNKNOWN':slot?.record_count===0?'NO_OP':'PARTIAL';
    const validSlot=slot && typeof slot==='object' && !Array.isArray(slot) &&
      typeof slot.source_present==='boolean' &&
      slot.field_id==='calibration_live_overlay' && slot.status===expectedStatus &&
      slot.source_key===(present?'calibration_live_overlay':null) &&
      slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
      slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
      (contract?.relation_id!==null || !present) &&
      (present?Number.isSafeInteger(slot.record_count) && slot.record_count>=0:
        slot.record_count===null) &&
      slot.record_count_kind===(present?'TOP_LEVEL_SOURCE_KEYS':null) &&
      slot.value===null && slot.promoted_to_evidence===false &&
      slot.completeness_verified===false;
    const counts=panel?.slot_status_counts;
    const audit=section?.field_audit;
    const validAudit=Array.isArray(audit) && audit.length===1 &&
      audit[0] && typeof audit[0]==='object' && !Array.isArray(audit[0]) &&
      audit[0].field_id===slot?.field_id && audit[0].status===slot?.status &&
      audit[0].source_present===slot?.source_present &&
      audit[0].source_key===slot?.source_key && audit[0].value===null &&
      audit[0].promoted_to_evidence===false &&
      audit[0].completeness_verified===false;
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(sections) || sections.length!==28 ||
       sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope || !section || section.section_id!=='CALIBRATION_LIVE_OVERLAY' ||
       section.status!==panel?.status || !validAudit ||
       !panel || panel.schema!=='MSC-RELATIONAL-CALIBRATION-OVERLAY-PANEL-1.0' ||
       panel.source_capability!=='CAP-225' || panel.audit_unit!=='LT-AUDIT-MIG-225' ||
       panel.relation_id!==contract.relation_id || panel.scope!==contract.scope ||
       panel.slot_count!==1 || !Array.isArray(panel.slots) || panel.slots.length!==1 ||
       !validSlot || !counts || typeof counts!=='object' || Array.isArray(counts) ||
       !statuses.every(k=>Number.isInteger(counts[k]) &&
         counts[k]===panel.slots.filter(x=>x.status===k).length) ||
       panel.status!==(panel.relation_id===null?'NO_OP':
         counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       panel.calibration_source_found!==present ||
       typeof panel.source_relation_id_verified!=='boolean' ||
       panel.calibration_profile_verified!==false ||
       panel.calibration_values_verified!==false ||
       panel.source_lineage_verified!==false ||
       panel.overlay_currentness_verified!==false ||
       panel.historical_live_separation_verified!==false ||
       panel.owner_promotion_verified!==false ||
       panel.consent_and_gates_verified!==false ||
       panel.domain_parity_verified!==false ||
       panel.full_run_passed!==false || !authority(panel.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Calibration Overlay unavailable; no installed profile, floor or approval inferred.</div>';
      notice.textContent='UNVERIFIED · calibration source contract unavailable';
      $('calibration-overlay-audit').textContent='CAP-225 · source, profile, owner promotion and runtime parity unverified.';
      return;
    }
    notice.textContent='Relation: '+esc(panel.relation_id||'unbound · catalog only')+
      ' · '+panel.status+' · '+counts.PARTIAL+' sourced/partial · '+
      counts.UNKNOWN+' unknown · '+counts.NO_OP+' no-op · calibration unverified';
    pane.innerHTML='<div class="canonical-record"><strong>calibration_live_overlay</strong><span>'+
      esc(slot.status)+' · '+(present?'bounded calibration source keys (contents hidden)':
      'no verified calibration overlay source')+' · no installed profile or promotion claimed</span></div>';
    $('calibration-overlay-audit').textContent=
      'CAP-225 · GE_Dashboard_Schema.json · source availability only; profile parameters, provenance, promotion, confidence, recency and writeback remain unverified.';
  }

  // CAP-226: a historical weekly goal is not an installed or active plan.
  function renderWeeklyObjective(){
    const pane=$('weekly-objective-fields'), notice=$('weekly-objective-status');
    const contract=state.canonical, sections=contract?.sections;
    const section=Array.isArray(sections)?sections[19]:null, panel=section?.panel_output;
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_weekly_objective_or_growth_state','mutates_counterpart_or_relationship_wall',
       'mutates_evidence_or_source_lineage','mutates_calibration_consent_or_gates',
       'runs_weekly_objective_or_band_engine','selects_or_activates_objective',
       'fabricates_growth_receipt'].every(k=>a[k]===false);
    const slot=panel?.slots?.[0], present=slot?.source_present===true;
    const expectedStatus=contract?.relation_id===null?'NO_OP':
      !present?'UNKNOWN':slot?.record_count===0?'NO_OP':'PARTIAL';
    const validSlot=slot && typeof slot==='object' && !Array.isArray(slot) &&
      typeof slot.source_present==='boolean' &&
      slot.field_id==='weekly_growth_objective' && slot.status===expectedStatus &&
      slot.source_key===(present?'weekly_growth_objective':null) &&
      slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
      slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
      (contract?.relation_id!==null || !present) &&
      (present?Number.isSafeInteger(slot.record_count) && slot.record_count>=0:
       slot.record_count===null) &&
      slot.record_count_kind===(present?'TOP_LEVEL_SOURCE_KEYS':null) &&
      slot.value===null && slot.promoted_to_evidence===false &&
      slot.completeness_verified===false;
    const counts=panel?.slot_status_counts;
    const audit=section?.field_audit;
    const validAudit=Array.isArray(audit) && audit.length===1 &&
      audit[0] && typeof audit[0]==='object' && !Array.isArray(audit[0]) &&
      audit[0].field_id===slot?.field_id && audit[0].status===slot?.status &&
      audit[0].source_present===slot?.source_present &&
      audit[0].source_key===slot?.source_key && audit[0].value===null &&
      audit[0].promoted_to_evidence===false &&
      audit[0].completeness_verified===false;
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(sections) || sections.length!==28 ||
       sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope || !section || section.section_id!=='WEEKLY_GROWTH_OBJECTIVE' ||
       section.status!==panel?.status || !validAudit ||
       !panel || panel.schema!=='MSC-RELATIONAL-WEEKLY-OBJECTIVE-PANEL-1.0' ||
       panel.source_capability!=='CAP-226' || panel.audit_unit!=='LT-AUDIT-MIG-226' ||
       panel.relation_id!==contract.relation_id || panel.scope!==contract.scope ||
       panel.slot_count!==1 || !Array.isArray(panel.slots) || panel.slots.length!==1 ||
       !validSlot || !counts || typeof counts!=='object' || Array.isArray(counts) ||
       !statuses.every(k=>Number.isInteger(counts[k]) &&
         counts[k]===panel.slots.filter(x=>x.status===k).length) ||
       panel.status!==(panel.relation_id===null?'NO_OP':
         counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       panel.weekly_objective_source_found!==present ||
       typeof panel.source_relation_id_verified!=='boolean' ||
       panel.objective_identity_verified!==false || panel.week_window_verified!==false ||
       panel.current_week_verified!==false || panel.live_active_verified!==false ||
       panel.same_week_carry_verified!==false || panel.growth_progress_verified!==false ||
       panel.sirius_clearance_verified!==false ||
       panel.historical_live_separation_verified!==false ||
       panel.owner_selection_verified!==false ||
       panel.domain_parity_verified!==false || panel.full_run_passed!==false ||
       !authority(panel.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Weekly objective unavailable or unverifiable; no live or selected goal inferred.</div>';
      notice.textContent='UNVERIFIED · weekly objective source contract unavailable';
      $('weekly-objective-audit').textContent='CAP-226 · source, current week, growth activation and runtime parity unverified.';
      return;
    }
    notice.textContent='Relation: '+esc(panel.relation_id||'unbound · catalog only')+
      ' · '+panel.status+' · '+counts.PARTIAL+' sourced/partial · '+
      counts.UNKNOWN+' unknown · '+counts.NO_OP+' no-op · current goal unverified';
    pane.innerHTML='<div class="canonical-record"><strong>weekly_growth_objective</strong><span>'+
      esc(slot.status)+' · '+(present?'bounded weekly source keys (contents hidden)':
      'no verified weekly objective source')+' · no activation or progress inferred</span></div>';
    $('weekly-objective-audit').textContent=
      'CAP-226 · GE_Dashboard_Schema.json · historical weekly goals cannot certify current week, installation, carry, owner selection, Sirius clearance or writeback.';
  }

  // CAP-227: preserve missingness and uncertainty; never infer confidence.
  function renderUnknownsConfidence(){
    const pane=$('unknowns-confidence-fields'), notice=$('unknowns-confidence-status');
    const contract=state.canonical, sections=contract?.sections;
    const section=Array.isArray(sections)?sections[23]:null, panel=section?.panel_output;
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_observations_or_evidence','mutates_counterpart_or_relationship_wall',
       'mutates_confidence_or_uncertainty_policy','mutates_calibration_consent_or_gates',
       'runs_confidence_or_uncertainty_engine','promotes_unknowns_to_negative_evidence',
       'fabricates_confidence_or_receipt'].every(k=>a[k]===false);
    const slot=panel?.slots?.[0], present=slot?.source_present===true;
    const expectedStatus=contract?.relation_id===null?'NO_OP':
      !present?'UNKNOWN':slot?.record_count===0?'NO_OP':'PARTIAL';
    const validSlot=slot && typeof slot==='object' && !Array.isArray(slot) &&
      typeof slot.source_present==='boolean' &&
      slot.field_id==='unknowns_and_confidence' && slot.status===expectedStatus &&
      slot.source_key===(present?'unknowns_and_confidence':null) &&
      slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
      slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
      (contract?.relation_id!==null || !present) &&
      (present?Number.isSafeInteger(slot.record_count) && slot.record_count>=0:
       slot.record_count===null) &&
      slot.record_count_kind===(present?'TOP_LEVEL_SOURCE_KEYS':null) &&
      slot.value===null && slot.promoted_to_evidence===false &&
      slot.completeness_verified===false;
    const counts=panel?.slot_status_counts;
    const audit=section?.field_audit;
    const validAudit=Array.isArray(audit) && audit.length===1 &&
      audit[0] && typeof audit[0]==='object' && !Array.isArray(audit[0]) &&
      audit[0].field_id===slot?.field_id && audit[0].status===slot?.status &&
      audit[0].source_present===slot?.source_present &&
      audit[0].source_key===slot?.source_key && audit[0].value===null &&
      audit[0].promoted_to_evidence===false && audit[0].completeness_verified===false;
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(sections) || sections.length!==28 ||
       sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope || !section || section.section_id!=='UNKNOWNS_AND_CONFIDENCE' ||
       section.status!==panel?.status || !validAudit ||
       !panel || panel.schema!=='MSC-RELATIONAL-UNKNOWNS-CONFIDENCE-PANEL-1.0' ||
       panel.source_capability!=='CAP-227' || panel.audit_unit!=='LT-AUDIT-MIG-227' ||
       panel.relation_id!==contract.relation_id || panel.scope!==contract.scope ||
       panel.slot_count!==1 || !Array.isArray(panel.slots) || panel.slots.length!==1 ||
       !validSlot || !counts || typeof counts!=='object' || Array.isArray(counts) ||
       !statuses.every(k=>Number.isInteger(counts[k]) &&
         counts[k]===panel.slots.filter(x=>x.status===k).length) ||
       panel.status!==(panel.relation_id===null?'NO_OP':
         counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       panel.unknowns_confidence_source_found!==present ||
       typeof panel.source_relation_id_verified!=='boolean' ||
       panel.unknowns_enumeration_verified!==false ||
       panel.missingness_coverage_verified!==false ||
       panel.censoring_and_conflicts_verified!==false ||
       panel.source_lineage_verified!==false ||
       panel.confidence_calibration_verified!==false ||
       panel.confidence_direction_verified!==false ||
       panel.historical_live_separation_verified!==false ||
       panel.missingness_interpreted_as_negative!==false ||
       panel.uncertainty_collapsed_to_certainty!==false ||
       panel.confidence_score_inferred!==false ||
       panel.domain_parity_verified!==false || panel.full_run_passed!==false ||
       !authority(panel.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Unknowns/Confidence unavailable or incomplete; no evidence direction or confidence inferred.</div>';
      notice.textContent='UNVERIFIED · uncertainty source contract unavailable';
      $('unknowns-confidence-audit').textContent='CAP-227 · missingness, conflict, calibration and runtime parity unverified.';
      return;
    }
    notice.textContent='Relation: '+esc(panel.relation_id||'unbound · catalog only')+
      ' · '+panel.status+' · '+counts.PARTIAL+' sourced/partial · '+
      counts.UNKNOWN+' unknown · '+counts.NO_OP+' no-op · confidence unverified';
    pane.innerHTML='<div class="canonical-record"><strong>unknowns_and_confidence</strong><span>'+
      esc(slot.status)+' · '+(present?'bounded uncertainty source keys (contents hidden)':
      'no verified uncertainty source')+' · no certainty, probability or direction inferred</span></div>';
    $('unknowns-confidence-audit').textContent=
      'CAP-227 · GE_Dashboard_Schema.json · missing/partial/censored information stays unknown; source coverage, conflicts, calibrated confidence and writeback remain unverified.';
  }

  // CAP-228: two distinct source audits, neither a persistence receipt validator.
  function renderPersistenceWriteback(){
    const pane=$('persistence-writeback-fields'), notice=$('persistence-writeback-status');
    const contract=state.canonical, sections=contract?.sections;
    const persistence=Array.isArray(sections)?sections[25]:null;
    const writeback=Array.isArray(sections)?sections[26]:null;
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const fields=['event_ledger_horizon','timeline_index_horizon','temporal_learning_horizon',
      'daily_state_date','event_register_horizon','runtime_state_date',
      'current_heads_date','writeback_receipt_id','repair_report_status'];
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['writes_storage_or_head_state','mutates_event_ledger_or_historian',
       'mutates_runtime_or_relation_state','mutates_consent_gates_or_calibration',
       'runs_persistence_or_readback','fabricates_receipt_or_repair_report']
        .every(k=>a[k]===false);
    const validPair=(section,id,expectedFields,sourceKey)=>{
      const panel=section?.panel_output, slots=panel?.slots, counts=panel?.slot_status_counts;
      if(!section || section.section_id!==id || !panel ||
         panel.schema!=='MSC-RELATIONAL-PERSISTENCE-WRITEBACK-PANEL-1.0' ||
         panel.source_capability!=='CAP-228' || panel.audit_unit!=='LT-AUDIT-MIG-228' ||
         panel.section_id!==id || panel.source_key!==sourceKey ||
         panel.relation_id!==contract.relation_id || panel.scope!==scope ||
         section.status!==panel.status ||
         panel.slot_count!==expectedFields.length ||
         !Array.isArray(slots) || slots.length!==expectedFields.length ||
         !Array.isArray(section.field_audit) || section.field_audit.length!==slots.length ||
         !counts || typeof counts!=='object' || Array.isArray(counts) ||
         !statuses.every(k=>Number.isInteger(counts[k]) &&
            counts[k]===slots.filter(x=>x.status===k).length) ||
         panel.status!==(panel.relation_id===null?'NO_OP':
            counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
         typeof panel.source_object_found!=='boolean' ||
         typeof panel.source_relation_id_verified!=='boolean' ||
         typeof panel.source_receipt_id_found!=='boolean' ||
         (id==='PERSISTENCE_RESULT' && panel.source_receipt_id_found!==false) ||
         panel.persisted_state_verified!==false ||
         panel.writeback_executed_verified!==false ||
         panel.readback_consistency_verified!==false ||
         panel.write_atomicity_verified!==false ||
         panel.restart_durability_verified!==false ||
         panel.horizon_coherence_verified!==false ||
         panel.receipt_authenticity_verified!==false ||
         panel.repair_report_verified!==false ||
         panel.source_lineage_verified!==false ||
         panel.domain_parity_verified!==false || panel.full_run_passed!==false ||
         !authority(panel.authority))return false;
      return slots.every((slot,i)=>{
        const present=slot?.source_present===true, audit=section.field_audit[i];
        const expectedStatus=contract.relation_id===null?'NO_OP':
          !present?'UNKNOWN':
          id==='PERSISTENCE_RESULT'?(slot.record_count===0?'NO_OP':'PARTIAL'):null;
        return slot && typeof slot==='object' && !Array.isArray(slot) &&
          typeof slot.source_present==='boolean' &&
          slot.field_id===expectedFields[i] &&
          (expectedStatus===null?['NO_OP','PARTIAL'].includes(slot.status):
           slot.status===expectedStatus) &&
          slot.source_key===(present?sourceKey:null) &&
          slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
          slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
          (contract.relation_id!==null || !present) &&
          (id==='PERSISTENCE_RESULT'?
            (present?Number.isSafeInteger(slot.record_count) && slot.record_count>=0:
                     slot.record_count===null) &&
            slot.record_count_kind===(present?'TOP_LEVEL_SOURCE_KEYS':null):
            slot.record_count===null && slot.record_count_kind===null) &&
          slot.value===null && slot.promoted_to_evidence===false &&
          slot.completeness_verified===false &&
          audit && typeof audit==='object' && !Array.isArray(audit) &&
          ['field_id','status','source_present','source_key','source_tier',
           'source_scope','record_count','record_count_kind','value',
           'promoted_to_evidence','completeness_verified']
            .every(k=>audit[k]===slot[k]);
      }) &&
      (id!=='WRITEBACK_VERIFICATION' ||
       panel.source_receipt_id_found ===
          (slots[7]?.source_present===true));
    };
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(sections) || sections.length!==28 ||
       sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope ||
       !validPair(persistence,'PERSISTENCE_RESULT',['persistence_result'],'persistence_result') ||
       !validPair(writeback,'WRITEBACK_VERIFICATION',fields,'writeback_verification')){
      pane.innerHTML='<div class="notice canonical-empty">Persistence/writeback source contract unavailable or incomplete. No storage, receipt or readback verified.</div>';
      notice.textContent='UNVERIFIED · persistence and writeback source contracts unavailable';
      $('persistence-writeback-audit').textContent='CAP-228 · write, readback, atomicity, durability and source parity not verified.';
      return;
    }
    const p=persistence.panel_output, w=writeback.panel_output;
    notice.textContent='Relation: '+esc(contract.relation_id||'unbound · catalog only')+
      ' · persistence '+p.status+' · writeback '+w.status+
      ' · '+w.slot_status_counts.PARTIAL+' writeback fields source-present (not validated)';
    const line=(slot)=>'<div class="canonical-record"><strong>'+esc(slot.field_id)+'</strong><span>'+
      esc(slot.status)+' · '+(slot.source_present?'bounded source reference (content hidden)':
      'no verified source field')+'</span></div>';
    pane.innerHTML='<div class="canonical-record"><strong>26 · Persistence Result</strong><span>'+
      esc(p.status)+' · no storage/readback clearance</span></div>'+
      p.slots.map(line).join('')+
      '<div class="canonical-record"><strong>27 · Writeback Verification</strong><span>'+
      esc(w.status)+' · 9 required fields · no horizon/receipt validation</span></div>'+
      w.slots.map(line).join('');
    $('persistence-writeback-audit').textContent=
      'CAP-228 · GE_Dashboard_Schema.json · source-only audit: no verified persisted state, authenticated receipt, matching readback, atomicity, restart durability, horizon coherence or executed EOD.';
  }

  // CAP-229: source receipt presence cannot authenticate a native execution.
  function renderFinalRunReceipt(){
    const pane=$('final-run-receipt-fields'), notice=$('final-run-receipt-status');
    const contract=state.canonical, sections=contract?.sections;
    const section=Array.isArray(sections)?sections[27]:null, panel=section?.panel_output;
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_receipts_or_runtime_state','mutates_storage_or_historian',
       'mutates_evidence_or_relational_wall','mutates_consent_gates_or_calibration',
       'runs_engines_or_writeback','promotes_historical_close_to_native_receipt',
       'fabricates_receipt_or_validation_pass'].every(k=>a[k]===false);
    const slot=panel?.slots?.[0], present=slot?.source_present===true;
    const expectedStatus=contract?.relation_id===null?'NO_OP':
      !present?'UNKNOWN':slot?.record_count===0?'NO_OP':'PARTIAL';
    const validSlot=slot && typeof slot==='object' && !Array.isArray(slot) &&
      typeof slot.source_present==='boolean' &&
      slot.field_id==='final_run_receipt' && slot.status===expectedStatus &&
      slot.source_key===(present?'final_run_receipt':null) &&
      slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
      slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
      (contract?.relation_id!==null || !present) &&
      (present?Number.isSafeInteger(slot.record_count) && slot.record_count>=0:
        slot.record_count===null) &&
      slot.record_count_kind===(present?'TOP_LEVEL_SOURCE_KEYS':null) &&
      slot.value===null && slot.promoted_to_evidence===false &&
      slot.completeness_verified===false;
    const counts=panel?.slot_status_counts;
    const audit=section?.field_audit;
    const validAudit=Array.isArray(audit) && audit.length===1 &&
      audit[0] && typeof audit[0]==='object' && !Array.isArray(audit[0]) &&
      ['field_id','status','source_present','source_key','source_tier',
       'source_scope','record_count','record_count_kind','value',
       'promoted_to_evidence','completeness_verified']
        .every(k=>audit[0][k]===slot?.[k]);
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(sections) || sections.length!==28 ||
       sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope || !section || section.section_id!=='FINAL_RUN_RECEIPT' ||
       section.status!==panel?.status || !validAudit ||
       !panel || panel.schema!=='MSC-RELATIONAL-FINAL-RUN-RECEIPT-PANEL-1.0' ||
       panel.source_capability!=='CAP-229' || panel.audit_unit!=='LT-AUDIT-MIG-229' ||
       panel.source_ref!=='GE_Dashboard_Schema.json' ||
       panel.relation_id!==contract.relation_id || panel.scope!==contract.scope ||
       panel.slot_count!==1 || !Array.isArray(panel.slots) || panel.slots.length!==1 ||
       !validSlot || !counts || typeof counts!=='object' || Array.isArray(counts) ||
       !statuses.every(k=>Number.isInteger(counts[k]) &&
         counts[k]===panel.slots.filter(x=>x.status===k).length) ||
       panel.status!==(panel.relation_id===null?'NO_OP':
         counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       panel.final_receipt_source_found!==present ||
       typeof panel.source_relation_id_verified!=='boolean' ||
       panel.receipt_authenticity_verified!==false ||
       panel.receipt_run_identity_verified!==false ||
       panel.receipt_source_lineage_verified!==false ||
       panel.engine_execution_verified!==false ||
       panel.required_sections_passed_verified!==false ||
       panel.writeback_and_readback_verified!==false ||
       panel.horizon_consistency_verified!==false ||
       panel.historical_live_separation_verified!==false ||
       panel.native_receipt_verified!==false ||
       panel.post_repair_validation_verified!==false ||
       panel.domain_parity_verified!==false ||
       panel.full_run_passed!==false || !authority(panel.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Final Run Receipt unavailable or unverified; no execution or PASS inferred.</div>';
      notice.textContent='UNVERIFIED · final receipt source contract unavailable';
      $('final-run-receipt-audit').textContent='CAP-229 · native receipt, source lineage, writeback and execution remain unverified.';
      return;
    }
    notice.textContent='Relation: '+esc(panel.relation_id||'unbound · catalog only')+
      ' · '+panel.status+' · '+counts.PARTIAL+' sourced/partial · '+
      counts.UNKNOWN+' unknown · '+counts.NO_OP+' no-op · run not validated';
    pane.innerHTML='<div class="canonical-record"><strong>final_run_receipt</strong><span>'+
      esc(slot.status)+' · '+(present?'bounded receipt source keys (contents hidden)':
      'no verified final receipt source')+' · native run and PASS unverified</span></div>';
    $('final-run-receipt-audit').textContent=
      'CAP-229 · GE_Dashboard_Schema.json · source presence only; native execution, section completeness, authenticated receipt, readback and post-repair batch PASS unverified.';
  }

  // CAP-230 / REP-017: source inventories are not a decoded live wall report.
  function renderLiveWallTracker(){
    const pane=$('live-wall-tracker-fields'), notice=$('live-wall-tracker-status');
    const contract=state.canonical, report=contract?.live_wall_tracker_report;
    const keys=['relationship_wall','snapshots','events','data_horizons','current_heads'];
    const obligations=['exact_source_horizon','packet_chronology','decoder_provenance',
      'live_delta_or_hold','confidence_and_coverage','open_cross_day_branches'];
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_live_wall_or_snapshots','mutates_formal_or_historical_wall',
       'mutates_evidence_or_source_lineage','mutates_consent_or_gates',
       'runs_ingest_decode_replay_or_calibration','creates_persisted_report_or_receipt',
       'infers_counterpart_private_state'].every(k=>a[k]===false);
    const slots=report?.slots, counts=report?.slot_status_counts;
    const validSlots=Array.isArray(slots) && slots.length===keys.length &&
      slots.every((slot,i)=>{
        if(!slot || typeof slot!=='object' || Array.isArray(slot) ||
           typeof slot.source_present!=='boolean')return false;
        const present=slot.source_present;
        const expected=contract?.relation_id===null?'NO_OP':
          !present?'UNKNOWN':slot.record_count===0?'NO_OP':'PARTIAL';
        return slot.field_id===keys[i] && slot.status===expected &&
          slot.source_key===(present?keys[i]:null) &&
          slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
          slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
          (contract?.relation_id!==null || !present) &&
          (present?Number.isSafeInteger(slot.record_count) && slot.record_count>=0:
           slot.record_count===null) &&
          slot.record_count_kind===(present?
            (keys[i]==='snapshots'||keys[i]==='events'?'INVENTORY_ROWS':'TOP_LEVEL_SOURCE_KEYS'):
            null) &&
          slot.value===null && slot.promoted_to_evidence===false &&
          slot.completeness_verified===false;
      });
    const validObligations=Array.isArray(report?.report_obligations) &&
      report.report_obligation_count===obligations.length &&
      report.report_obligations.length===obligations.length &&
      report.report_obligations.every((item,i)=>item &&
        typeof item==='object' && !Array.isArray(item) &&
        item.field_id===obligations[i] &&
        item.status===(contract?.relation_id===null?'NO_OP':'UNKNOWN') &&
        item.verified===false && item.value===null);
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(contract.sections) ||
       contract.sections.length!==28 ||
       contract.sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope ||
       !report || report.schema!=='MSC-RELATIONAL-LIVE-WALL-TRACKER-REPORT-1.0' ||
       report.source_capability!=='CAP-230' || report.audit_unit!=='LT-AUDIT-MIG-230' ||
       report.report_id!=='REP-017' ||
       report.report_kind!=='VERSIONED_LIVE_SOURCE_AUDIT_ONLY' ||
       report.relation_id!==contract.relation_id || report.scope!==scope ||
       report.slot_count!==keys.length || !validSlots || !validObligations ||
       !counts || typeof counts!=='object' || Array.isArray(counts) ||
       !statuses.every(k=>Number.isInteger(counts[k]) &&
         counts[k]===slots.filter(x=>x.status===k).length) ||
       report.status!==(report.relation_id===null?'NO_OP':
          counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       report.actual_packet_horizon_verified!==false ||
       report.chronology_verified!==false || report.decoder_verified!==false ||
       report.live_wall_currentness_verified!==false ||
       report.live_vs_formal_separation_verified!==false ||
       report.delta_or_hold_verified!==false || report.confidence_verified!==false ||
       report.open_branches_verified!==false ||
       report.packet_inventory_complete!==false ||
       report.source_lineage_verified!==false ||
       report.persistence_verified!==false ||
       report.domain_parity_verified!==false || report.full_run_passed!==false ||
       !authority(report.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Live Wall Tracker unavailable or unverifiable; no live wall, packet chronology or report completion inferred.</div>';
      notice.textContent='UNVERIFIED · Live Wall Tracker source contract unavailable';
      $('live-wall-tracker-audit').textContent='CAP-230 · source coverage, wall currentness and live/formal separation not verified.';
      return;
    }
    notice.textContent='Relation: '+esc(report.relation_id||'unbound · catalog only')+
      ' · '+report.status+' · '+counts.PARTIAL+' populated source inventories · '+
      counts.UNKNOWN+' missing · live report unverified';
    const line=s=>'<div class="canonical-record"><strong>'+esc(s.field_id)+
      '</strong><span>'+esc(s.status)+' · '+(s.source_present?
        'bounded source'+(s.record_count_kind==='INVENTORY_ROWS'?
          ' · '+s.record_count+' rows (may be truncated)':' keys (contents hidden)'):
        'no source verified')+'</span></div>';
    pane.innerHTML=slots.map(line).join('')+
      '<div class="canonical-record"><strong>Required live-report checks</strong><span>All six require native evidence</span></div>'+
      report.report_obligations.map(x=>'<div class="canonical-record"><strong>'+
        esc(x.field_id)+'</strong><span>'+esc(x.status)+' · not verified</span></div>').join('');
    $('live-wall-tracker-audit').textContent=
      'REP-017 · packet order, exact horizon, decode, delta/hold, confidence, branches and live/formal separation are unverified. No wall or source mutation.';
  }

  // CAP-231 / REP-018: formal close source inventory is not a certified frozen wall.
  function renderFormalEODMasterWall(){
    const pane=$('formal-eod-master-wall-fields'), notice=$('formal-eod-master-wall-status');
    const contract=state.canonical, report=contract?.formal_eod_master_wall_report;
    const keys=['eod_closes','formal_states','snapshots','migration_wall_snapshots','migration_head_seeds'];
    const obligations=['frozen_formal_state','formal_delta_and_morphology',
      'open_branch_carry','selection_and_enactment','exact_source_horizon',
      'close_writeback_and_readback'];
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_formal_or_live_wall','mutates_historical_migration_state',
       'mutates_evidence_or_lineage','mutates_selection_consent_or_gates',
       'runs_eod_replay_or_calibration','creates_close_or_writeback_receipt',
       'promotes_historical_to_native','infers_counterpart_private_state']
        .every(k=>a[k]===false);
    const slots=report?.slots, counts=report?.slot_status_counts;
    const validSlots=Array.isArray(slots) && slots.length===keys.length &&
      slots.every((slot,i)=>{
        if(!slot || typeof slot!=='object' || Array.isArray(slot) ||
           typeof slot.source_present!=='boolean')return false;
        const present=slot.source_present;
        const expected=contract?.relation_id===null?'NO_OP':
          !present?'UNKNOWN':slot.record_count===0?'NO_OP':'PARTIAL';
        return slot.field_id===keys[i] && slot.status===expected &&
          slot.source_key===(present?keys[i]:null) &&
          slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
          slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
          (contract?.relation_id!==null || !present) &&
          (present?Number.isSafeInteger(slot.record_count) && slot.record_count>=0:
           slot.record_count===null) &&
          slot.record_count_kind===(present?'BOUNDED_INVENTORY_ROWS':null) &&
          slot.value===null && slot.promoted_to_evidence===false &&
          slot.completeness_verified===false;
      });
    const validObligations=Array.isArray(report?.report_obligations) &&
      report.report_obligation_count===obligations.length &&
      report.report_obligations.length===obligations.length &&
      report.report_obligations.every((item,i)=>item &&
        typeof item==='object' && !Array.isArray(item) &&
        item.field_id===obligations[i] &&
        item.status===(contract?.relation_id===null?'NO_OP':'UNKNOWN') &&
        item.verified===false && item.value===null);
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(contract.sections) ||
       contract.sections.length!==28 ||
       contract.sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope ||
       !report || report.schema!=='MSC-RELATIONAL-FORMAL-EOD-MASTER-WALL-REPORT-1.0' ||
       report.source_capability!=='CAP-231' || report.audit_unit!=='LT-AUDIT-MIG-231' ||
       report.report_id!=='REP-018' || report.report_kind!=='FORMAL_EOD_SOURCE_AUDIT_ONLY' ||
       report.relation_id!==contract.relation_id || report.scope!==scope ||
       report.slot_count!==keys.length || !validSlots || !validObligations ||
       !counts || typeof counts!=='object' || Array.isArray(counts) ||
       !statuses.every(k=>Number.isInteger(counts[k]) &&
         counts[k]===slots.filter(x=>x.status===k).length) ||
       report.status!==(report.relation_id===null?'NO_OP':
          counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       report.frozen_formal_state_verified!==false ||
       report.formal_delta_morphology_verified!==false ||
       report.branch_carry_verified!==false || report.selection_enactment_verified!==false ||
       report.exact_source_horizon_verified!==false || report.writeback_readback_verified!==false ||
       report.native_close_receipt_verified!==false ||
       report.legacy_import_separated_from_native!==true ||
       report.migration_source_promoted_to_native_formal!==false ||
       report.inventory_complete!==false || report.source_lineage_verified!==false ||
       report.domain_parity_verified!==false || report.full_run_passed!==false ||
       !authority(report.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Formal EOD Master Wall unavailable or unverifiable. No frozen state, close or writeback inferred.</div>';
      notice.textContent='UNVERIFIED · Formal EOD source contract unavailable';
      $('formal-eod-master-wall-audit').textContent='CAP-231 · close freeze, source lineage, versioning and readback not verified.';
      return;
    }
    notice.textContent='Relation: '+esc(report.relation_id||'unbound · catalog only')+
      ' · '+report.status+' · '+counts.PARTIAL+' populated inventories · '+
      counts.UNKNOWN+' unknown · formal close unverified';
    const line=slot=>'<div class="canonical-record"><strong>'+esc(slot.field_id)+
      '</strong><span>'+esc(slot.status)+' · '+(slot.source_present?
        'bounded inventory '+slot.record_count+' rows (may be truncated, contents hidden)':
        'no verified source')+'</span></div>';
    pane.innerHTML=slots.map(line).join('')+
      '<div class="canonical-record"><strong>Required formal EOD checks</strong><span>All six require native close evidence</span></div>'+
      report.report_obligations.map(item=>'<div class="canonical-record"><strong>'+
        esc(item.field_id)+'</strong><span>'+esc(item.status)+' · not verified</span></div>').join('');
    $('formal-eod-master-wall-audit').textContent=
      'REP-018 · native freeze, delta/morphology, branches, selection/enactment, exact horizon and readback unverified. Historical imports remain separate.';
  }


  // CAP-232: historical sources cannot backfill measured live/formal state.
  function renderHistoricalWall(){
    const pane=$('historical-wall-fields'), notice=$('historical-wall-status');
    const contract=state.canonical, report=contract?.historical_wall_report;
    const keys=['migration_wall_snapshots','migration_head_seeds','snapshots','eod_closes','measurement_cutovers'];
    const obligations=['historical_source_horizon','historical_wall_topology',
      'historical_frontier','source_cutoff_and_calendar_lock',
      'model_and_decoder_version_pin','historical_numeric_support'];
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_historical_sources_or_imports','mutates_live_or_formal_wall',
       'mutates_evidence_or_lineage','mutates_consent_or_gates',
       'runs_replay_recalibration_or_ingest','creates_persisted_wall_or_receipt',
       'promotes_historical_to_native','infers_counterpart_private_state']
        .every(k=>a[k]===false);
    const slots=report?.slots, counts=report?.slot_status_counts;
    const validSlots=Array.isArray(slots) && slots.length===keys.length &&
      slots.every((slot,i)=>{
        if(!slot || typeof slot!=='object' || Array.isArray(slot) ||
           typeof slot.source_present!=='boolean')return false;
        const present=slot.source_present;
        const expected=contract?.relation_id===null?'NO_OP':
          !present?'UNKNOWN':slot.record_count===0?'NO_OP':'PARTIAL';
        return slot.field_id===keys[i] && slot.status===expected &&
          slot.source_key===(present?keys[i]:null) &&
          slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
          slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
          (contract?.relation_id!==null || !present) &&
          (present?Number.isSafeInteger(slot.record_count) && slot.record_count>=0:
           slot.record_count===null) &&
          slot.record_count_kind===(present?'BOUNDED_INVENTORY_ROWS':null) &&
          slot.value===null && slot.promoted_to_evidence===false &&
          slot.completeness_verified===false;
      });
    const validObligations=Array.isArray(report?.report_obligations) &&
      report.report_obligation_count===obligations.length &&
      report.report_obligations.length===obligations.length &&
      report.report_obligations.every((item,i)=>item &&
        typeof item==='object' && !Array.isArray(item) &&
        item.field_id===obligations[i] &&
        item.status===(contract?.relation_id===null?'NO_OP':'UNKNOWN') &&
        item.verified===false && item.value===null);
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(contract.sections) ||
       contract.sections.length!==28 ||
       contract.sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope ||
       !report || report.schema!=='MSC-RELATIONAL-HISTORICAL-WALL-REPORT-1.0' ||
       report.source_capability!=='CAP-232' || report.audit_unit!=='LT-AUDIT-MIG-232' ||
       report.report_id!=='REP-019' || report.report_kind!=='HISTORICAL_SOURCE_AUDIT_ONLY' ||
       report.relation_id!==contract.relation_id || report.scope!==scope ||
       report.slot_count!==keys.length || !validSlots || !validObligations ||
       !counts || typeof counts!=='object' || Array.isArray(counts) ||
       !statuses.every(k=>Number.isInteger(counts[k]) &&
         counts[k]===slots.filter(x=>x.status===k).length) ||
       report.status!==(report.relation_id===null?'NO_OP':
          counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       report.historical_state_reconstructed_verified!==false ||
       report.source_cutoff_verified!==false ||
       report.topology_verified!==false || report.frontier_verified!==false ||
       report.historical_numeric_support_verified!==false ||
       report.calendar_lock_verified!==false || report.version_pin_verified!==false ||
       report.source_lineage_verified!==false ||
       report.historical_vs_live_separation_verified!==false ||
       report.legacy_import_promoted_to_native!==false ||
       report.hindsight_used_as_historical_evidence!==false ||
       report.inventory_complete!==false || report.persistence_verified!==false ||
       report.domain_parity_verified!==false || report.full_run_passed!==false ||
       !authority(report.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Historical Wall unavailable or unverifiable. No reconstructed state, topology or frontier inferred.</div>';
      notice.textContent='UNVERIFIED · Historical Wall source contract unavailable';
      $('historical-wall-audit').textContent='CAP-232 · source horizon, cutoff, model pinning, topology and frontier unverified.';
      return;
    }
    notice.textContent='Relation: '+esc(report.relation_id||'unbound · catalog only')+
      ' · '+report.status+' · '+counts.PARTIAL+' populated inventories · '+
      counts.UNKNOWN+' unknown · historical wall reconstruction unverified';
    const line=slot=>'<div class="canonical-record"><strong>'+esc(slot.field_id)+
      '</strong><span>'+esc(slot.status)+' · '+(slot.source_present?
        'bounded inventory '+slot.record_count+' rows (may be truncated, contents hidden)':
        'no verified source')+'</span></div>';
    pane.innerHTML=slots.map(line).join('')+
      '<div class="canonical-record"><strong>Required historical wall checks</strong><span>All six require source-locked replay evidence</span></div>'+
      report.report_obligations.map(item=>'<div class="canonical-record"><strong>'+
        esc(item.field_id)+'</strong><span>'+esc(item.status)+' · not verified</span></div>').join('');
    $('historical-wall-audit').textContent=
      'REP-019 · historical source horizon, calendar cutoff, topology, frontier, decoder/model pin and numeric support unverified. Imported artifacts remain separate from live/formal state.';
  }

  // CAP-233 / REP-020: inventory is not a calendar-locked comparison.
  function renderHistoricalLiveComparison(){
    const pane=$('historical-live-comparison-fields'), notice=$('historical-live-comparison-status');
    const contract=state.canonical, report=contract?.historical_live_comparison_report;
    const fields=['migration_wall_snapshots','migration_head_seeds','relationship_wall',
      'events','current_heads','snapshots'];
    const lanes=['HISTORICAL_IMPORT','HISTORICAL_IMPORT','LIVE_CANDIDATE_UNVERIFIED',
      'LIVE_CANDIDATE_UNVERIFIED','LIVE_CANDIDATE_UNVERIFIED','UNCLASSIFIED_SOURCE'];
    const obligations=['historical_state_at_cutoff','live_state_at_matching_cutoff',
      'calendar_locked_alignment','state_delta','gap_inventory','gap_velocity',
      'morphology_comparison'];
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_historical_or_live_wall','mutates_formal_heads_or_source_cursors',
       'mutates_evidence_or_lineage','mutates_consent_or_gates',
       'runs_replay_decode_or_recalibration','creates_persisted_comparison_or_receipt',
       'infers_counterpart_private_state','reclassifies_missing_coverage_as_negative']
        .every(k=>a[k]===false);
    const slots=report?.slots, counts=report?.slot_status_counts;
    const validSlots=Array.isArray(slots) && slots.length===fields.length &&
      slots.every((slot,i)=>{
        if(!slot || typeof slot!=='object' || Array.isArray(slot) ||
           typeof slot.source_present!=='boolean')return false;
        const present=slot.source_present;
        const expected=contract?.relation_id===null?'NO_OP':
          !present?'UNKNOWN':slot.record_count===0?'NO_OP':'PARTIAL';
        const kind=['migration_wall_snapshots','migration_head_seeds','events','snapshots']
          .includes(fields[i])?'BOUNDED_INVENTORY_ROWS':'TOP_LEVEL_SOURCE_KEYS';
        return slot.field_id===fields[i] && slot.source_lane===lanes[i] &&
          slot.status===expected &&
          slot.source_key===(present?fields[i]:null) &&
          slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
          slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
          (contract?.relation_id!==null || !present) &&
          (present?Number.isSafeInteger(slot.record_count) && slot.record_count>=0:
           slot.record_count===null) &&
          slot.record_count_kind===(present?kind:null) &&
          slot.value===null && slot.promoted_to_evidence===false &&
          slot.completeness_verified===false;
      });
    const validObligations=Array.isArray(report?.report_obligations) &&
      report.report_obligation_count===obligations.length &&
      report.report_obligations.length===obligations.length &&
      report.report_obligations.every((item,i)=>item &&
        typeof item==='object' && !Array.isArray(item) &&
        item.field_id===obligations[i] &&
        item.status===(contract?.relation_id===null?'NO_OP':'UNKNOWN') &&
        item.verified===false && item.value===null);
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(contract.sections) ||
       contract.sections.length!==28 ||
       contract.sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope ||
       !report || report.schema!=='MSC-RELATIONAL-HISTORICAL-LIVE-COMPARISON-REPORT-1.0' ||
       report.source_capability!=='CAP-233' || report.audit_unit!=='LT-AUDIT-MIG-233' ||
       report.report_id!=='REP-020' ||
       report.report_kind!=='HISTORICAL_LIVE_SOURCE_AUDIT_ONLY' ||
       report.relation_id!==contract.relation_id || report.scope!==scope ||
       report.slot_count!==fields.length || !validSlots || !validObligations ||
       !counts || typeof counts!=='object' || Array.isArray(counts) ||
       !statuses.every(k=>Number.isInteger(counts[k]) &&
         counts[k]===slots.filter(x=>x.status===k).length) ||
       report.status!==(report.relation_id===null?'NO_OP':
         counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       report.historical_state_verified!==false || report.live_state_verified!==false ||
       report.historical_live_calendar_lock_verified!==false ||
       report.matched_cutoffs_verified!==false ||
       report.state_delta_verified!==false ||
       report.gap_inventory_verified!==false ||
       report.gap_velocity_verified!==false ||
       report.morphology_verified!==false ||
       report.sample_coverage_verified!==false ||
       report.hindsight_firewall_verified!==false ||
       report.historical_source_promoted_to_live!==false ||
       report.phase_shift_mode_applied!==false ||
       report.inventory_complete!==false || report.source_lineage_verified!==false ||
       report.persistence_verified!==false ||
       report.domain_parity_verified!==false || report.full_run_passed!==false ||
       !authority(report.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Historical–live comparison contract unavailable or unverifiable. No calendar-locked delta, gap velocity or morphology inferred.</div>';
      notice.textContent='UNVERIFIED · historical–live comparison contract unavailable';
      $('historical-live-comparison-audit').textContent=
        'CAP-233 · calendar alignment, state/delta, gap coverage and morphology unverified.';
      return;
    }
    notice.textContent='Relation: '+esc(report.relation_id||'unbound · catalog only')+
      ' · '+report.status+' · '+counts.PARTIAL+' sourced/partial inventories · '+
      counts.UNKNOWN+' unknown · no numeric comparison validated';
    const line=slot=>'<div class="canonical-record"><strong>'+
      esc(slot.field_id)+'</strong><span>'+esc(slot.source_lane)+' · '+esc(slot.status)+
      ' · '+(slot.source_present?'bounded '+slot.record_count_kind.toLowerCase()+
        ' '+slot.record_count+' (may be truncated; contents hidden)':'no verified source')+
      '</span></div>';
    pane.innerHTML=slots.map(line).join('')+
      '<div class="canonical-record"><strong>Required comparison checks</strong><span>All seven require calendar-locked source verification</span></div>'+
      report.report_obligations.map(item=>'<div class="canonical-record"><strong>'+
        esc(item.field_id)+'</strong><span>'+esc(item.status)+' · not verified</span></div>').join('');
    $('historical-live-comparison-audit').textContent=
      'REP-020 · calendar-locked historical/live states, deltas, gap inventory, gap velocity and morphology unverified. No phase shift, source promotion, hindsight backfill or mutation.';
  }

  // CAP-234: prediction source inventory is not verified scoring or outcomes.
  function renderPredictionRegister(){
    const pane=$('prediction-register-fields'), notice=$('prediction-register-status');
    const contract=state.canonical, report=contract?.prediction_register_report;
    const fields=['prediction_register_entries','forecasts'];
    const lanes=['NATIVE_PREREGISTRATION_INVENTORY','FORECAST_CONTEXT_NOT_PREDICTION_OUTCOMES'];
    const obligations=['preregistered_claim','frozen_evidence_cutoff','explicit_falsifier',
      'naturalistic_outcome','score_and_error','resolution_status','append_only_lineage'];
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_preregistration_or_scores','mutates_predictions_or_forecasts',
       'mutates_evidence_or_provenance','mutates_consent_gates_or_relational_wall',
       'runs_scoring_or_outcome_adjudication','fabricates_prediction_outcome_or_receipt',
       'promotes_forecasts_to_outcome_evidence'].every(k=>a[k]===false);
    const slots=report?.slots, counts=report?.slot_status_counts;
    const validSlots=Array.isArray(slots) && slots.length===fields.length &&
      slots.every((slot,i)=>{
        if(!slot || typeof slot!=='object' || Array.isArray(slot) ||
           typeof slot.source_present!=='boolean')return false;
        const present=slot.source_present;
        const expected=contract?.relation_id===null?'NO_OP':
          !present?'UNKNOWN':slot.record_count===0?'NO_OP':'PARTIAL';
        return slot.field_id===fields[i] && slot.source_lane===lanes[i] &&
          slot.status===expected &&
          slot.source_key===(present?fields[i]:null) &&
          slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
          slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
          (contract?.relation_id!==null || !present) &&
          (present?Number.isSafeInteger(slot.record_count) && slot.record_count>=0:
           slot.record_count===null) &&
          slot.record_count_kind===(present?'BOUNDED_INVENTORY_ROWS':null) &&
          slot.value===null && slot.promoted_to_evidence===false &&
          slot.completeness_verified===false;
      });
    const validObligations=Array.isArray(report?.report_obligations) &&
      report.report_obligation_count===obligations.length &&
      report.report_obligations.length===obligations.length &&
      report.report_obligations.every((item,i)=>item &&
        typeof item==='object' && !Array.isArray(item) &&
        item.field_id===obligations[i] &&
        item.status===(contract?.relation_id===null?'NO_OP':'UNKNOWN') &&
        item.verified===false && item.value===null);
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(contract.sections) ||
       contract.sections.length!==28 ||
       contract.sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope ||
       !report || report.schema!=='MSC-RELATIONAL-PREDICTION-REGISTER-REPORT-1.0' ||
       report.source_capability!=='CAP-234' || report.audit_unit!=='LT-AUDIT-MIG-234' ||
       report.report_id!=='REP-021' ||
       report.report_kind!=='PREDICTION_REGISTER_SOURCE_AUDIT_ONLY' ||
       report.relation_id!==contract.relation_id || report.scope!==scope ||
       report.slot_count!==fields.length || !validSlots || !validObligations ||
       !counts || typeof counts!=='object' || Array.isArray(counts) ||
       !statuses.every(k=>Number.isInteger(counts[k]) &&
         counts[k]===slots.filter(x=>x.status===k).length) ||
       report.status!==(report.relation_id===null?'NO_OP':
         counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       report.native_register_source_found!==slots[0].source_present ||
       report.forecast_context_source_found!==slots[1].source_present ||
       report.preregistered_claims_verified!==false ||
       report.frozen_cutoffs_verified!==false ||
       report.falsifiers_verified!==false ||
       report.naturalistic_outcomes_verified!==false ||
       report.score_error_verified!==false ||
       report.resolution_status_verified!==false ||
       report.append_only_lineage_verified!==false ||
       report.snapshot_inventory_complete!==false ||
       report.source_project_parity_verified!==false ||
       report.cross_relation_exposure!==false ||
       report.confidence_or_forecast_promoted_to_outcome!==false ||
       report.domain_parity_verified!==false || report.full_run_passed!==false ||
       !authority(report.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Prediction Register source contract unavailable or unverifiable. No prediction outcome or scoring inferred.</div>';
      notice.textContent='UNVERIFIED · prediction report contract unavailable';
      $('prediction-register-audit').textContent=
        'CAP-234 · preregistration, cutoff, falsifier, naturalistic outcome, scoring and lineage unverified.';
      return;
    }
    notice.textContent='Relation: '+esc(report.relation_id||'unbound · catalog only')+
      ' · '+report.status+' · '+counts.PARTIAL+' sourced/partial inventories · '+
      counts.UNKNOWN+' unknown · no prediction outcomes verified';
    const line=slot=>'<div class="canonical-record"><strong>'+
      esc(slot.field_id)+'</strong><span>'+esc(slot.source_lane)+' · '+esc(slot.status)+
      ' · '+(slot.source_present?'bounded inventory rows: '+slot.record_count+
        ' (may be truncated; contents hidden)':'no verified source')+
      '</span></div>';
    pane.innerHTML=slots.map(line).join('')+
      '<div class="canonical-record"><strong>Required prediction-register checks</strong><span>All seven require native, frozen-cutoff and source-project verification</span></div>'+
      report.report_obligations.map(item=>'<div class="canonical-record"><strong>'+
        esc(item.field_id)+'</strong><span>'+esc(item.status)+' · not verified</span></div>').join('');
    $('prediction-register-audit').textContent=
      'REP-021 · source availability only; no verified frozen claim, falsifier, outcome, score/error, append-only integrity or persisted native readback. Forecast context is not outcome evidence.';
  }

  // CAP-235 / REP-024: calibration source rows never certify promotion.
  function renderCalibrationAudit(){
    const pane=$('calibration-audit-fields'), notice=$('calibration-audit-status');
    const contract=state.canonical, report=contract?.calibration_audit_report;
    const fields=['calibration_residual_evaluations','calibration_candidate_staging_evaluations',
      'calibration_historical_replay_validations','calibration_append_only_promotions'];
    const lanes=['NATIVE_RESIDUAL_INVENTORY','STAGED_CANDIDATES_NOT_APPROVED',
      'REPLAY_ATTEMPTS_NOT_ACCEPTANCE','PROMOTION_RECORDS_NOT_VERIFIED_AUTHORITY'];
    const obligations=['old_calibration_baseline','proposed_new_calibration',
      'source_grounded_anchors','measured_residuals','historical_replay_validation',
      'owner_promotion_decision','append_only_version_lineage'];
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=contract?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const authority=a=>a && typeof a==='object' && !Array.isArray(a) &&
      a.output_tier==='TIER3 / MODEL-DERIVED' && a.read_only===true &&
      ['mutates_calibration_profiles_or_candidates','mutates_replay_validations_or_promotions',
       'mutates_relational_wall_or_live_state','mutates_evidence_or_provenance',
       'mutates_consent_or_gates','executes_calibration_replay_or_promotion',
       'fabricates_replay_pass_or_promotion_receipt'].every(k=>a[k]===false);
    const slots=report?.slots, counts=report?.slot_status_counts;
    const validSlots=Array.isArray(slots) && slots.length===fields.length &&
      slots.every((slot,i)=>{
        if(!slot || typeof slot!=='object' || Array.isArray(slot) ||
           typeof slot.source_present!=='boolean')return false;
        const present=slot.source_present;
        const expected=contract?.relation_id===null?'NO_OP':
          !present?'UNKNOWN':slot.record_count===0?'NO_OP':'PARTIAL';
        return slot.field_id===fields[i] && slot.source_lane===lanes[i] &&
          slot.status===expected &&
          slot.source_key===(present?fields[i]:null) &&
          slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
          slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
          (contract?.relation_id!==null || !present) &&
          (present?Number.isSafeInteger(slot.record_count) && slot.record_count>=0:
           slot.record_count===null) &&
          slot.record_count_kind===(present?'BOUNDED_INVENTORY_ROWS':null) &&
          slot.value===null && slot.promoted_to_evidence===false &&
          slot.completeness_verified===false;
      });
    const validObligations=Array.isArray(report?.report_obligations) &&
      report.report_obligation_count===obligations.length &&
      report.report_obligations.length===obligations.length &&
      report.report_obligations.every((item,i)=>item &&
        typeof item==='object' && !Array.isArray(item) &&
        item.field_id===obligations[i] &&
        item.status===(contract?.relation_id===null?'NO_OP':'UNKNOWN') &&
        item.verified===false && item.value===null);
    if(contract?.schema!==canonicalSchema || contract?.source_schema!==canonicalSourceSchema ||
       contract.section_count!==28 || !Array.isArray(contract.sections) ||
       contract.sections.length!==28 ||
       contract.sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       contract.scope!==scope ||
       !report || report.schema!=='MSC-RELATIONAL-CALIBRATION-AUDIT-REPORT-1.0' ||
       report.source_capability!=='CAP-235' || report.audit_unit!=='LT-AUDIT-MIG-235' ||
       report.report_id!=='REP-024' ||
       report.report_kind!=='CALIBRATION_AUDIT_SOURCE_INVENTORY_ONLY' ||
       report.relation_id!==contract.relation_id || report.scope!==scope ||
       report.slot_count!==fields.length || !validSlots || !validObligations ||
       !counts || typeof counts!=='object' || Array.isArray(counts) ||
       !statuses.every(k=>Number.isInteger(counts[k]) &&
         counts[k]===slots.filter(x=>x.status===k).length) ||
       report.status!==(report.relation_id===null?'NO_OP':
         counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       report.native_residual_inventory_found!==slots[0].source_present ||
       report.native_staging_inventory_found!==slots[1].source_present ||
       report.native_replay_inventory_found!==slots[2].source_present ||
       report.native_promotion_inventory_found!==slots[3].source_present ||
       report.old_new_parameter_parity_verified!==false ||
       report.anchor_eligibility_verified!==false ||
       report.residual_accuracy_verified!==false ||
       report.replay_validation_verified!==false ||
       report.owner_promotion_verified!==false ||
       report.consent_gates_verified!==false ||
       report.append_only_lineage_verified!==false ||
       report.historical_live_separation_verified!==false ||
       report.bounded_inventories_complete!==false ||
       report.source_project_parity_verified!==false ||
       report.cross_relation_exposure!==false ||
       report.staging_treated_as_promotion!==false ||
       report.replay_attempt_treated_as_validation!==false ||
       report.domain_parity_verified!==false || report.full_run_passed!==false ||
       !authority(report.authority)){
      pane.innerHTML='<div class="notice canonical-empty">Calibration audit source contract unavailable or unverified. No replay validation or promotion inferred.</div>';
      notice.textContent='UNVERIFIED · calibration audit contract unavailable';
      $('calibration-audit-audit').textContent=
        'REP-024 · anchor, residual, replay and promotion authority not verified.';
      return;
    }
    notice.textContent='Relation: '+esc(report.relation_id||'unbound · catalog only')+
      ' · '+report.status+' · '+counts.PARTIAL+' sourced/partial inventories · '+
      counts.UNKNOWN+' unknown · no calibration changes verified';
    const line=slot=>'<div class="canonical-record"><strong>'+
      esc(slot.field_id)+'</strong><span>'+esc(slot.source_lane)+' · '+esc(slot.status)+
      ' · '+(slot.source_present?'bounded source rows: '+slot.record_count+
        ' (may be truncated; contents hidden)':'no verified source')+'</span></div>';
    pane.innerHTML=slots.map(line).join('')+
      '<div class="canonical-record"><strong>Required calibration audit checks</strong><span>All seven require native validation and source parity</span></div>'+
      report.report_obligations.map(item=>'<div class="canonical-record"><strong>'+
        esc(item.field_id)+'</strong><span>'+esc(item.status)+' · not verified</span></div>').join('');
    $('calibration-audit-audit').textContent=
      'REP-024 · source availability only; no certified old/new calibration, anchor, residual, replay PASS, owner promotion, consent or append-only integrity.';
  }

  // CAP-236: source inventory never establishes an executed repair or regression PASS.
  function renderRepairRegression(){
    const pane=$('repair-regression-fields'), notice=$('repair-regression-status');
    const c=state.canonical, r=c?.repair_regression_report;
    const fields=["repair_cases","focused_regression_runs","cross_regression_runs","pending_live_validations"];
    const lanes=["REPAIR_CASE_SOURCE_NOT_VERIFIED_FIX","FOCUSED_TEST_SOURCE_NOT_VERIFIED_PASS","CROSS_REGRESSION_SOURCE_NOT_VERIFIED_PASS","PENDING_VALIDATION_NOT_ACCEPTANCE"];
    const checks=["source_grounded_fault_and_reproduction","scoped_repair_and_change_lineage","focused_regression_fixture_and_result","cross_regression_side_effect_check","regression_failure_and_reopen_policy","pending_live_validation_resolution","migration_freeze_defect_disposition","owner_review_and_native_receipt"];
    const flags=["native_repair_source_wired","focused_regression_executed","cross_regression_executed","live_validation_executed","repair_verified","fix_authorized","regression_result_verified","migration_freeze_cleared","bounded_inventories_complete","source_project_parity_verified","cross_relation_exposure","claimed_pass_treated_as_verified","source_artifact_treated_as_executable_result","domain_parity_verified","full_run_passed"];
    const auth=["executes_focused_or_cross_regressions","executes_or_approves_repairs","mutates_evidence_or_provenance","mutates_relational_wall_or_calibration","mutates_consent_or_gates","clears_migration_freeze_defects","fabricates_pass_or_repair_receipts"];
    const scope=c?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const slots=r?.slots, counts=r?.slot_status_counts;
    const validSlots=Array.isArray(slots) && slots.length===fields.length &&
      slots.every((s,i)=>{
        const present=s?.source_present;
        const expected=c?.relation_id===null?'NO_OP':!present?'UNKNOWN':
          s.record_count===0?'NO_OP':'PARTIAL';
        return s && typeof s==='object' && !Array.isArray(s) &&
          typeof present==='boolean' && s.field_id===fields[i] &&
          s.source_lane===lanes[i] && s.status===expected &&
          s.source_key===(present?fields[i]:null) &&
          s.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
          s.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
          (c?.relation_id!==null || !present) &&
          (present?Number.isSafeInteger(s.record_count) && s.record_count>=0 &&
            s.record_count<=200:s.record_count===null) &&
          s.record_count_kind===(present?'BOUNDED_INVENTORY_ROWS':null) &&
          s.value===null && s.promoted_to_evidence===false &&
          s.completeness_verified===false;
      });
    const validChecks=Array.isArray(r?.report_obligations) &&
      r.report_obligation_count===checks.length &&
      r.report_obligations.length===checks.length &&
      r.report_obligations.every((o,i)=>o && o.field_id===checks[i] &&
        o.status===(c?.relation_id===null?'NO_OP':'UNKNOWN') &&
        o.verified===false && o.value===null);
    if(c?.schema!==canonicalSchema || c?.source_schema!==canonicalSourceSchema ||
       c.section_count!==28 || !Array.isArray(c.sections) || c.sections.length!==28 ||
       c.sections.some((x,i)=>!x || x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1) ||
       c.scope!==scope || !r ||
       r.schema!=='MSC-RELATIONAL-REPAIR-REGRESSION-REPORT-1.0' ||
       r.source_capability!=='CAP-236' || r.audit_unit!=='LT-AUDIT-MIG-236' ||
       r.report_kind!=='REPAIR_REGRESSION_SOURCE_AUDIT_ONLY' ||
       r.relation_id!==c.relation_id || r.scope!==scope ||
       r.slot_count!==fields.length || !validSlots || !validChecks ||
       !counts || !statuses.every(k=>Number.isInteger(counts[k]) &&
          counts[k]===slots.filter(x=>x.status===k).length) ||
       r.status!==(r.relation_id===null?'NO_OP':counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       !flags.every(k=>r[k]===false) ||
       r.authority?.output_tier!=='TIER3 / MODEL-DERIVED' ||
       r.authority?.read_only!==true || !auth.every(k=>r.authority[k]===false)){
      pane.innerHTML='<div class="notice canonical-empty">Repair/Regression report unavailable or invalid. No verified repair or PASS.</div>';
      notice.textContent='UNVERIFIED · repair report contract unavailable';
      $('repair-regression-audit').textContent='CAP-236 · no verified repair or regression receipt';
      return;
    }
    notice.textContent='Relation: '+esc(r.relation_id||'unbound · catalog only')+
      ' · '+r.status+' · no native repair producer wired; no checks run';
    pane.innerHTML=slots.map(s=>'<div class="canonical-record"><strong>'+
      esc(s.field_id)+'</strong><span>'+esc(s.source_lane)+' · '+esc(s.status)+
      ' · '+(s.source_present?'bounded rows: '+s.record_count+' (not a PASS)':
        'no verified source')+'</span></div>').join('')+
      '<div class="canonical-record"><strong>Required verification</strong>'+
      '<span>All eight checks require native and owner validation</span></div>'+
      r.report_obligations.map(o=>'<div class="canonical-record"><strong>'+
        esc(o.field_id)+'</strong><span>'+esc(o.status)+
        ' · not verified</span></div>').join('');
    $('repair-regression-audit').textContent=
      'CAP-236 · historical C03 artifacts are not executable regression, repair approval, freeze clearance or source parity.';
  }

  // CAP-237: inspector only checks structural presence; no provenance promotion.
  function renderEvidenceProvenance(){
    const pane=$('evidence-provenance-fields'),notice=$('evidence-provenance-status');
    const c=state.canonical, r=c?.evidence_provenance_inspector;
    const fields=["events","text_payloads","text_correction_sequences","user_corrections","audit"];
    const lanes=["NATIVE_EVENT_SOURCE_NOT_VERIFIED_PROVENANCE","TEXT_PAYLOAD_SOURCE_NOT_HASH_AUDIT","TEXT_CORRECTION_SOURCE_NOT_LINEAGE_PROOF","USER_CORRECTIONS_NOT_AUTHORIZATION_PROOF","AUDIT_RECORDS_NOT_APPEND_ONLY_CHAIN_PROOF"];
    const eventFields=["source_kind","source_ref","source_revision_id","evidence_unit_id","source_tier","event_time","available_to_engine_at","ingested_at"];
    const checks=["source_identity_and_revision","evidence_unit_uniqueness","source_tier_and_eligibility","event_time_and_knowledge_cutoff","raw_text_hash_integrity","normalization_and_correction_lineage","append_only_correction_and_audit_chain","owner_attribution_and_consent_authority","cross_fabric_provenance_reconciliation"];
    const flags=["source_project_parity_verified","native_evidence_authenticity_verified","source_identity_authenticated","source_revision_authenticated","evidence_unit_uniqueness_verified","raw_text_hash_rechecked","bitemporal_cutoff_verified","correction_lineage_verified","audit_chain_verified","owner_authority_verified","ingest_provenance_reconciled","cross_relation_exposure","source_payload_exposed","source_reference_promoted_to_evidence","bounded_inventories_complete","domain_parity_verified","full_run_passed"];
    const auth=["mutates_raw_evidence","mutates_corrections_or_audit","mutates_relational_wall_or_heads","mutates_consent_or_gates","promotes_source_tier","executes_ingest_or_replay","fabricates_provenance_receipt"];
    const statuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const scope=c?.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY';
    const slots=r?.slots,counts=r?.slot_status_counts;
    const validSlots=Array.isArray(slots)&&slots.length===fields.length&&
      slots.every((s,i)=>{
        const present=s?.source_present;
        const status=c?.relation_id===null?'NO_OP':!present?'UNKNOWN':
          s.record_count===0?'NO_OP':'PARTIAL';
        return s&&typeof s==='object'&&!Array.isArray(s)&&typeof present==='boolean'&&
          s.field_id===fields[i]&&s.source_lane===lanes[i]&&s.status===status&&
          s.source_key===(present?fields[i]:null)&&
          s.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null)&&
          s.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null)&&
          (c?.relation_id!==null||!present)&&
          (present?Number.isSafeInteger(s.record_count)&&s.record_count>=0&&
            s.record_count<=200:s.record_count===null)&&
          s.record_count_kind===(present?'BOUNDED_INVENTORY_ROWS':null)&&
          s.value===null&&s.promoted_to_evidence===false&&s.completeness_verified===false;
      });
    const n=slots?.[0]?.record_count;
    const validAudit=Array.isArray(r?.event_field_audit)&&
      r.event_provenance_field_count===eventFields.length&&
      r.event_field_audit.length===eventFields.length&&
      r.event_field_audit.every((a,i)=>a&&a.field_id===eventFields[i]&&
        a.status===(c?.relation_id===null?'NO_OP':!slots[0].source_present?'UNKNOWN':
          n===0?'NO_OP':'PARTIAL')&&
        a.record_count_kind==='BOUNDED_EVENT_FIELD_PRESENCE'&&
        (n===null?a.present_count===null&&a.missing_count===null:
          Number.isSafeInteger(a.present_count)&&a.present_count>=0&&
          Number.isSafeInteger(a.missing_count)&&a.missing_count>=0&&
          a.present_count+a.missing_count===n)&&
        a.verified===false&&a.value===null);
    const samples=r?.event_samples;
    const validSamples=Array.isArray(samples)&&r.event_sample_limit===10&&
      samples.length===(n===null?0:Math.min(n,10))&&
      samples.every((s,i)=>s&&s.ordinal===i+1&&
        s.provenance_verified===false&&Array.isArray(s.missing_fields)&&
        s.missing_fields.every(f=>eventFields.includes(f))&&
        new Set(s.missing_fields).size===s.missing_fields.length);
    const validChecks=Array.isArray(r?.inspection_obligations)&&
      r.inspection_obligation_count===checks.length&&
      r.inspection_obligations.length===checks.length&&
      r.inspection_obligations.every((o,i)=>o&&o.field_id===checks[i]&&
        o.status===(c?.relation_id===null?'NO_OP':'UNKNOWN')&&
        o.verified===false&&o.value===null);
    if(c?.schema!==canonicalSchema||c?.source_schema!==canonicalSourceSchema||
       c.section_count!==28||!Array.isArray(c.sections)||c.sections.length!==28||
       c.sections.some((x,i)=>!x||x.section_id!==canonicalSectionIds[i]||x.ordinal!==i+1)||
       c.scope!==scope||!r||r.schema!=='MSC-RELATIONAL-EVIDENCE-PROVENANCE-INSPECTOR-1.0'||
       r.source_capability!=='CAP-237'||r.audit_unit!=='LT-AUDIT-MIG-237'||
       r.report_kind!=='EVIDENCE_PROVENANCE_REDACTED_FIELD_INSPECTION_ONLY'||
       r.relation_id!==c.relation_id||r.scope!==scope||
       r.slot_count!==fields.length||!validSlots||!validAudit||!validSamples||!validChecks||
       !counts||!statuses.every(k=>Number.isInteger(counts[k])&&
         counts[k]===slots.filter(s=>s.status===k).length)||
       r.status!==(r.relation_id===null?'NO_OP':counts.PARTIAL>0?'PARTIAL':'UNKNOWN')||
       !flags.every(k=>r[k]===false)||
       r.authority?.output_tier!=='TIER3 / MODEL-DERIVED'||
       r.authority?.read_only!==true||!auth.every(k=>r.authority[k]===false)){
      pane.innerHTML='<div class="notice canonical-empty">Evidence/Provenance inspector contract missing or invalid. No source verification claimed.</div>';
      notice.textContent='UNVERIFIED · provenance inspector unavailable';
      $('evidence-provenance-audit').textContent='CAP-237 · source provenance not authenticated.';
      return;
    }
    notice.textContent='Relation: '+esc(r.relation_id||'unbound · catalog only')+
      ' · '+r.status+' · evidence contents hidden; no identity, hashes or chain verified';
    pane.innerHTML=slots.map(s=>'<div class="canonical-record"><strong>'+
      esc(s.field_id)+'</strong><span>'+esc(s.source_lane)+' · '+esc(s.status)+
      ' · '+(s.source_present?'bounded rows: '+s.record_count+' (not verified)':
        'no verified source')+'</span></div>').join('')+
      '<div class="canonical-record"><strong>Event provenance field presence</strong>'+
      '<span>Only structural presence counts · source values hidden</span></div>'+
      r.event_field_audit.map(a=>'<div class="canonical-record"><strong>'+
        esc(a.field_id)+'</strong><span>'+esc(a.status)+' · '+
        (a.present_count===null?'source unavailable':'present: '+a.present_count+
        ', missing: '+a.missing_count)+' · not authenticated</span></div>').join('')+
      samples.map(s=>'<div class="canonical-record"><strong>Bounded event #'+
        s.ordinal+'</strong><span>'+(!s.missing_fields.length?
          'Declared fields present; still unverified':'Missing declared fields: '+
          s.missing_fields.map(esc).join(', '))+'</span></div>').join('')+
      '<div class="canonical-record"><strong>Provenance verification obligations</strong>'+
      '<span>All nine remain UNKNOWN pending independent validation</span></div>'+
      r.inspection_obligations.map(o=>'<div class="canonical-record"><strong>'+
        esc(o.field_id)+'</strong><span>'+esc(o.status)+
        ' · not verified</span></div>').join('');
    $('evidence-provenance-audit').textContent=
      'CAP-237 · bounded native field presence is not source authentication, hash verification, correction chain integrity, consent or cross-Fabric reconciliation.';
  }

  // CAP-215: read-only brief availability. Never interpret missing evidence
  // as a morning run, invent observations, or expose raw counterpart data.
  function renderMorningBrief(){
    const pane=$('morning-brief-fields'), notice=$('morning-brief-status');
    const sections=Array.isArray(state.canonical?.sections)?state.canonical.sections:[];
    const morningSection=sections.find(x=>x && typeof x==='object' && x.section_id==='MORNING_OPERATING_BRIEF');
    const brief=morningSection?.panel_output;
    const slotStatuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const sectionCounts=state.canonical?.section_status_counts;
    const validRecords=items=>Array.isArray(items) && items.every(item=>
      item && typeof item==='object' && !Array.isArray(item));
    const validBriefAuthority=authority=>authority && typeof authority==='object' &&
      !Array.isArray(authority) && authority.output_tier==='TIER3 / MODEL-DERIVED' &&
      authority.read_only===true &&
      ['mutates_evidence','mutates_live_or_master_wall','mutates_consent_or_gates',
        'infers_counterpart_private_state','auto_executes_objectives',
        'fabricates_morning_receipt_or_writeback'].every(key=>authority[key]===false);
    const validBriefSource=slot=>{
      const present=typeof slot.source_key==='string' && slot.source_key.length>0;
      return (present || slot.source_key===null) && slot.source_present===present &&
        slot.source_tier===(present?'READ_ONLY_SOURCE_REFERENCE':null) &&
        slot.source_scope===(present?'VERIFIED_RELATION_BOUNDED_SNAPSHOT':null) &&
        // CAP-215 projects references only; raw values or evidence promotion fail closed.
        slot.value===null && slot.promoted_to_evidence===false &&
        slot.completeness_verified===false &&
        // Counts describe bounded source snapshots, not invented or unsafe records.
        (slot.record_count===null ||
          (present && Number.isSafeInteger(slot.record_count) && slot.record_count>=0)) &&
        // Unbound catalogs carry no relation evidence; missing sources are never partial.
        (brief.relation_id!==null || !present) &&
        (present ? (slot.status==='PARTIAL' || slot.status==='NO_OP') :
          slot.status===(brief.relation_id===null?'NO_OP':'UNKNOWN'));
    };
    if(state.canonical?.schema!==canonicalSchema || state.canonical?.source_schema!==canonicalSourceSchema ||
       state.canonical?.section_count!==28 || state.canonical?.sections?.length!==28 ||
       sections.some((x,i)=>!x || typeof x!=='object' || Array.isArray(x) ||
         x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1 ||
         !slotStatuses.includes(x.status) ||
         x.requires_domain_parity_validation!==true ||
         x.model_output_is_evidence!==false || x.mutates_authoritative_state!==false ||
         !validCanonicalSources(x.available_sources) || !validRecords(x.field_audit)) ||
       !sectionCounts || typeof sectionCounts!=='object' || Array.isArray(sectionCounts) ||
       !slotStatuses.every(status=>Number.isInteger(sectionCounts[status]) &&
         sectionCounts[status]===sections.filter(x=>x.status===status).length) ||
       !brief || brief.schema!=='MSC-RELATIONAL-MORNING-OPERATING-BRIEF-1.0' ||
       !validBriefAuthority(brief.authority) ||
       // Availability does not certify a morning run, source report, or writeback.
       brief.source_morning_brief_validated!==false ||
       brief.domain_parity_verified!==false || brief.full_run_passed!==false ||
       brief.report_date!==null || brief.narrative!==null ||
       brief.relation_id!==state.canonical.relation_id ||
       brief.scope!==(brief.relation_id===null?'UNBOUND_CATALOG_ONLY':'RELATION_SCOPED_READ_ONLY') ||
       brief.scope!==state.canonical.scope ||
       brief.slot_count!==15 ||
       !Array.isArray(brief.slots) || brief.slots.length!==15 ||
       brief.slots.some((x,i)=>!x || typeof x!=='object' || Array.isArray(x) ||
         x.field_id!==morningBriefSlotIds[i] || !slotStatuses.includes(x.status) ||
         !validBriefSource(x)) ||
       !brief.slot_status_counts || typeof brief.slot_status_counts!=='object' ||
       Array.isArray(brief.slot_status_counts) ||
       !slotStatuses.every(status=>Number.isInteger(brief.slot_status_counts[status]) &&
         brief.slot_status_counts[status]===brief.slots.filter(x=>x.status===status).length) ||
       brief.status!==(brief.relation_id===null?'NO_OP':
         brief.slot_status_counts.PARTIAL>0?'PARTIAL':'UNKNOWN') ||
       morningSection.status!==brief.status){
      pane.innerHTML='<div class="notice canonical-empty">Morning Brief unavailable or incomplete; no synthetic replacement.</div>';
      notice.textContent='UNVERIFIED · source-contract projection unavailable';
      $('morning-brief-audit').textContent='CAP-215 · C02/C03 · source report validated: no · authoritative writeback: not verified · source-contract projection unavailable or incomplete.';
      return;
    }
    const counts=brief.slot_status_counts;
    notice.textContent='Relation: '+(brief.relation_id||'unbound · catalog only')+
      ' · '+brief.status+' · '+String(counts.PARTIAL||0)+' sourced/partial · '+
      String(counts.UNKNOWN||0)+' unknown · '+String(counts.NO_OP||0)+' no-op'+
      ' · complete morning run not verified';
    pane.innerHTML=brief.slots.map(x=>
      '<div class="canonical-record"><strong>'+esc(x.field_id)+'</strong>'+
      '<span>'+esc(x.status)+(x.source_key?' · source '+esc(x.source_key):' · source not present')+
      (Number.isInteger(x.record_count)?' · '+x.record_count+' bounded records':'')+
      ' · '+(x.source_present?'read-only source reference':'no inferred value')+'</span></div>'
    ).join('');
    $('morning-brief-audit').textContent=
      'CAP-215 · C02/C03 · source report validated: no · authoritative writeback: not verified · '+
      'owner controls, consent and gates unchanged. Report is an availability audit, not an executed morning brief.';
  }

  function renderCanonical(){
    renderCurrentHeads();
    renderDataHorizons();
    renderSystemHealth();
    renderThorRuntime();
    renderObservableCounterpart();
    renderRelationshipWall();
    renderBoundaryGate();
    renderTemporalContext();
    renderTrajectory();
    renderCalibrationOverlay();
    renderWeeklyObjective();
    renderUnknownsConfidence();
    renderPersistenceWriteback();
    renderFinalRunReceipt();
    renderLiveWallTracker();
    renderFormalEODMasterWall();
    renderHistoricalWall();
    renderHistoricalLiveComparison();
    renderPredictionRegister();
    renderCalibrationAudit();
    renderRepairRegression();
    renderEvidenceProvenance();
    const pane=$('canonical-sections');
    const contract=state.canonical;
    if(!contract || !Array.isArray(contract.sections)){
      // A null projection also represents an intentional in-flight reset; keep
      // its existing loading status. A malformed returned contract must fail closed.
      if(contract){
        $('canonical-status').textContent='SCHEMA ERROR · canonical section list unavailable';
        $('canonical-count').textContent='NOT VERIFIED';
        $('canonical-audit').textContent='Missing or malformed canonical sections; structural parity not verified.';
      }
      pane.innerHTML='<div class="notice canonical-empty">Canonical contract unavailable. No sections inferred.</div>';
      renderMorningBrief();
      return;
    }
    if(contract.schema!==canonicalSchema || contract.source_schema!==canonicalSourceSchema){
      $('canonical-status').textContent='SCHEMA ERROR · unsupported canonical dashboard contract version';
      $('canonical-count').textContent='NOT VERIFIED';
      $('canonical-audit').textContent='Canonical or source schema mismatch; no source-contract content rendered.';
      pane.innerHTML='<div class="notice canonical-empty">FAIL_GE2_DASH_CONTRACT_015 · Unsupported dashboard contract version.</div>';
      renderMorningBrief();
      return;
    }
    if(contract.section_count!==28 || contract.sections.length!==28){
      $('canonical-status').textContent='SCHEMA ERROR · expected 28 canonical sections; declared '+String(contract.section_count)+', received '+String(contract.sections.length);
      $('canonical-count').textContent='NOT VERIFIED';
      $('canonical-audit').textContent='Section count mismatch; structural parity not verified and no source-contract content rendered.';
      pane.innerHTML='<div class="notice canonical-empty">FAIL_GE2_DASH_CONTRACT_015 · Incomplete dashboard section contract.</div>';
      renderMorningBrief();
      return;
    }
    // Invalid section statuses, totals, or nested records invalidate the whole contract.
    const validRecords=items=>Array.isArray(items) && items.every(item=>
      item && typeof item==='object' && !Array.isArray(item));
    const sectionStatuses=['PARTIAL','UNKNOWN','NO_OP','NOT_APPLICABLE'];
    const sectionCounts=contract.section_status_counts;
    if(contract.sections.some((x,i)=>!x || typeof x!=='object' || Array.isArray(x) ||
       x.section_id!==canonicalSectionIds[i] || x.ordinal!==i+1 || !sectionStatuses.includes(x.status) ||
       x.requires_domain_parity_validation!==true ||
       x.model_output_is_evidence!==false || x.mutates_authoritative_state!==false ||
       !validCanonicalSources(x.available_sources) || !validRecords(x.field_audit)) ||
       !sectionCounts || typeof sectionCounts!=='object' || Array.isArray(sectionCounts) ||
       !sectionStatuses.every(status=>Number.isInteger(sectionCounts[status]) &&
         sectionCounts[status]===contract.sections.filter(x=>x.status===status).length)){
      $('canonical-status').textContent='SCHEMA ERROR · invalid canonical section contract';
      $('canonical-count').textContent='NOT VERIFIED';
      $('canonical-audit').textContent='Section identity/order/ordinal, authority flags, status totals, or record shape invalid; no source-contract content rendered.';
      pane.innerHTML='<div class="notice canonical-empty">FAIL_GE2_DASH_CONTRACT_015 · Invalid dashboard section contract.</div>';
      renderMorningBrief();
      return;
    }
    const query=$('canonical-search').value.trim().toLowerCase();
    const filter=$('canonical-filter').value;
    const shown=contract.sections.filter(x=>(filter==='ALL'||x.status===filter)&&
      (!query||(String(x.title)+' '+String(x.section_id)+' '+String(x.group)).toLowerCase().includes(query)));
    pane.innerHTML=shown.map(section=>{
      const sources=(section.available_sources||[]).map(x=>
        '<div class="canonical-record"><strong>'+esc(x.source_key)+'</strong><span>Read-only source reference'+(Number.isInteger(x.record_count)?' · '+x.record_count+' records':'')+' · no evidence promotion</span></div>'
      ).join('');
      const audit=(section.field_audit||[]).map(canonicalFieldLine).join('');
      return '<details class="canonical-section"><summary><span class="mono">'+esc(String(section.ordinal).padStart(2,'0'))+'</span><strong class="canonical-title">'+esc(section.title)+'</strong><span class="canonical-state" data-state="'+esc(section.status)+'">'+esc(section.status)+'</span></summary>'+
        '<div class="canonical-detail"><div class="canonical-note">Source section '+esc(section.section_id)+' · '+esc(section.group)+' · Domain parity not yet validated.</div>'+
        (sources||'<div class="canonical-record canonical-note">No source reference in the current relation scope.</div>')+
        '<div class="canonical-note">Field-by-field audit</div>'+audit+'</div></details>';
    }).join('')||'<div class="notice canonical-empty">No sections match this filter. All 28 remain in the underlying contract.</div>';
    renderMorningBrief();
    const counts=sectionCounts;
    $('canonical-status').textContent='Relation: '+(contract.relation_id||'unbound · catalog only')+
      ' · '+String(counts.PARTIAL||0)+' PARTIAL · '+String(counts.UNKNOWN||0)+' UNKNOWN · '+
      String(counts.NO_OP||0)+' NO_OP · '+String(counts.NOT_APPLICABLE||0)+' NOT_APPLICABLE'+
      ' · displaying '+shown.length+' of 28';
    $('canonical-count').textContent=String(contract.section_count)+' REQUIRED';
    $('canonical-audit').textContent='Source: GE_Dashboard_Schema.json · '+
      'structural parity '+(contract.contract_audit?.structural_parity?'verified':'unverified')+
      ' · field/domain parity '+(contract.contract_audit?.full_run_passed?'verified':'not yet verified')+
      ' · no source evidence, gate, consent, or live-wall writes.';
  }

  async function refreshCanonical(){
    const requestedRelationId=state.relationId;
    const requestVersion=++canonicalRequestVersion;
    const isCurrent=()=>requestVersion===canonicalRequestVersion && requestedRelationId===state.relationId;
    const query=requestedRelationId?'?relation_id='+encodeURIComponent(requestedRelationId):'';
    try{
      const projection=await req('/api/relational/dashboard/canonical'+query);
      // Ignore superseded responses, but fail closed if the current response
      // belongs to another relation (including an unbound catalog).
      if(!isCurrent()) return;
      if(!projection || typeof projection!=='object' || Array.isArray(projection) ||
         projection.relation_id!==(requestedRelationId||null)){
        throw new Error('canonical dashboard relation scope mismatch');
      }
      state.canonical=projection;
      renderCanonical();
    }catch(e){
      // An older failure must never clear a newer projection or its audit.
      if(!isCurrent()) return;
      state.canonical=null;
      renderMorningBrief();
      renderCurrentHeads();
      renderDataHorizons();
      renderSystemHealth();
      renderThorRuntime();
    renderObservableCounterpart();
    renderRelationshipWall();
    renderBoundaryGate();
    renderTemporalContext();
    renderTrajectory();
    renderCalibrationOverlay();
    renderWeeklyObjective();
    renderUnknownsConfidence();
    renderPersistenceWriteback();
    renderFinalRunReceipt();
    renderLiveWallTracker();
    renderFormalEODMasterWall();
    renderHistoricalWall();
    renderHistoricalLiveComparison();
    renderPredictionRegister();
    renderCalibrationAudit();
    renderRepairRegression();
    renderEvidenceProvenance();
      $('canonical-status').textContent='Canonical dashboard unavailable: '+e.message;
      $('canonical-count').textContent='NOT VERIFIED';
      $('canonical-audit').textContent='No fallback synthetic dashboard generated.';
      $('canonical-sections').innerHTML='<div class="notice canonical-empty">Source contract unavailable. No sections silently omitted or synthesized.</div>';
    }
  }

  async function refresh(){
    const requestedRelationId=state.relationId;
    const requestVersion=++relationalRequestVersion;
    const isCurrent=()=>requestVersion===relationalRequestVersion && requestedRelationId===state.relationId;
    setMode('LOADING','warn'); $('message').textContent='Refreshing Relational Calibration Node…';
    try{
      const identity=await req('/api/identity/state');
      if(!isCurrent()) return;
      state.people=identity.people||[]; renderPeople();
      const q=requestedRelationId?'?relation_id='+encodeURIComponent(requestedRelationId)+'&limit=200':'?limit=200';
      const data=await req('/api/relational/state'+q);
      // A superseded result must not replace the selected relation's state.
      if(!isCurrent()) return;
      if(!requestedRelationId) renderRelations(data);
      state.data=data; render();
      setMode('LIVE','good');
      $('message').textContent='RC7/V2.2 + MUAC R6 relational state live. Process, formal selection, enactment, consent, calibration, and evidence remain separately attributable.';
    }catch(e){
      if(!isCurrent()) return;
      // A failed current refresh must not leave previous evidence/gates presented as live.
      state.data=null;
      render();
      setMode('ERROR','bad'); $('message').textContent='Relational node unavailable: '+e.message;
    }
    if(isCurrent()) await refreshCanonical(); // Preserve the contract catalog when current state loading fails.
  }

  async function reviewCandidate(candidateId,action){
    if(!candidateId)return;
    if(action==='approve'&&!window.confirm('Approve this relational ingest candidate? Learning Thor replay approval may create immutable evidence in the bound relation, but will not install wall/calibration values.'))return;
    try{
      const x=await post('/api/relational/ingest-candidates/'+encodeURIComponent(candidateId)+'/review',{
        action,
        note: action==='approve'?'Approved from Relational Calibration review':'Rejected from Relational Calibration review'
      });
      const c=x.candidate||{};
      const m=c.materialization||{};
      if(m.status){
        $('candidate-result').textContent='Candidate '+action+'d · materialization '+m.status+(m.event_id?' · event '+m.event_id:'')+(m.reason?' · '+m.reason:'');
      }else{
        $('candidate-result').textContent='Candidate '+action+'d.';
      }
      await refresh();
    }catch(e){$('candidate-result').textContent='Candidate review failed: '+e.message}
  }

  async function selectRelation(relationId){
    state.relationId=relationId;
    $('relation').value=relationId;
    // Invalidate pending requests before clearing the previous relation's display.
    relationalRequestVersion++;
    canonicalRequestVersion++;
    state.data=null;
    state.canonical=null;
    render();
    $('canonical-status').textContent='Refreshing canonical dashboard for selected relation…';
    $('canonical-count').textContent='NOT VERIFIED';
    $('canonical-audit').textContent='Waiting for the selected relation-scoped source contract.';
    renderCanonical();
    await refresh();
  }

  async function addRelation(){
    const a=$('person-a').value,b=$('person-b').value;
    if(!a||!b||a===b){$('relation-result').textContent='Choose two different canonical people.';return}
    try{
      const x=await post('/api/relational/relations',{person_a_id:a,person_b_id:b,label:$('relation-label').value.trim(),model_epoch:'epoch-1'});
      const relation=x.relation;
      if(!relation || typeof relation.relation_id!=='string' || !relation.relation_id){
        throw new Error('missing created relation ID');
      }
      // A scoped refresh does not repopulate the relation picker: add the new entry explicitly.
      const select=$('relation');
      if(!Array.from(select.options).some(option=>option.value===relation.relation_id)){
        const option=document.createElement('option');
        option.value=relation.relation_id;
        option.textContent=relation.label||personName(a)+' ↔ '+personName(b);
        select.add(option);
      }
      $('relation-result').textContent='Relation ready · '+relation.relation_id;
      await selectRelation(relation.relation_id);
    }catch(e){$('relation-result').textContent='Relation creation failed: '+e.message}
  }

  async function addGate(){
    if(!state.relationId){$('gate-result').textContent='Choose a relation first.';return}
    const key=$('gate-key').value.trim();
    if(!key){$('gate-result').textContent='Gate key is required.';return}
    try{
      const x=await post('/api/relational/gates',{
        relation_id:state.relationId,gate_key:key,direction:$('gate-direction').value.trim()||'mutual',
        gate_type:$('gate-type').value,state:$('gate-state').value,
        consent_required:true,confidence:Number($('gate-confidence').value||1),note:$('gate-note').value.trim()
      });
      $('gate-result').textContent='Gate versioned · '+x.gate.gate_id+' · v'+x.gate.version;
      await refresh();
    }catch(e){$('gate-result').textContent='Gate update failed: '+e.message}
  }

  $('canonical-search').oninput=renderCanonical;
  $('canonical-filter').onchange=renderCanonical;
  $('refresh').onclick=refresh;
  $('relation').onchange=e=>{selectRelation(e.target.value)};
  $('relation-add').onclick=addRelation;
  $('gate-add').onclick=addGate;
  refresh();
})();