(() => {
  const $=id=>document.getElementById(id);
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let state={plans:[],summary:{},selected:null,currentPlan:null,sources:null,translation:null};

  async function req(url,opts={}){
    const r=await fetch(url,{cache:'no-store',...opts});let p={};try{p=await r.json()}catch(_){}
    if(!r.ok)throw new Error(p.detail||p.error||('HTTP '+r.status));return p;
  }
  const post=(url,body)=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  function selectedPlan(){return state.plans.find(x=>x.plan_id===state.selected)||null}
  function planSummary(p){
    const s=p?.summary||{};
    if(p?.migration_type==='learning_thor')return `${s.artifacts??0} artifacts · ${s.phases??0} phases`;
    return `${s.people??0} people · ${s.assertions??0} assertions`;
  }
  function renderMetrics(){
    const s=state.summary||{};$('m-plans').textContent=s.plans??0;$('m-draft').textContent=s.draft??0;$('m-approved').textContent=s.approved??0;$('m-running').textContent=s.running??0;$('m-applied').textContent=s.applied??0;$('m-rolled').textContent=(s.rolled_back??0)+(s.failed??0);
  }
  function renderPlans(){
    $('plans').innerHTML=state.plans.length?state.plans.map(p=>`<button class="plan ${p.plan_id===state.selected?'active':''}" data-plan="${esc(p.plan_id)}"><strong>${esc(p.migration_type)} · ${esc(p.status)}</strong><span>${esc(planSummary(p))}</span><small class="mono">${esc(p.bundle_sha256)}</small><small>${esc(p.created_at)}</small></button>`).join(''):'<div class="notice">No migration plans yet.</div>';
    document.querySelectorAll('[data-plan]').forEach(b=>b.onclick=()=>selectPlan(b.dataset.plan));
  }
  async function selectPlan(id){
    state.selected=id;renderPlans();
    try{
      const x=await req('/api/migrations/plans/'+encodeURIComponent(id));const p=x.plan;
      state.currentPlan=p;
      const summary=p.summary||{};
      $('plan-title').textContent=`${p.migration_type} · ${p.status}`;
      $('plan-summary').innerHTML=`<b>${esc(planSummary(p))}</b><br><span class="mono">${esc(p.bundle_sha256)}</span><br>created by ${esc(p.created_by)} · ${esc(p.created_at)}${p.failure?'<br><span class="bad">'+esc(p.failure)+'</span>':''}`;
      $('approval-hash').value=p.bundle_sha256||'';
      $('targets').innerHTML=(p.targets||[]).length?(p.targets||[]).map(t=>`<div class="target"><strong>${esc(t.target_kind)}</strong><span class="mono">${esc(t.target_ref)}</span><small>${esc(JSON.stringify(t.metadata||{}))}</small>${p.migration_type==='learning_thor'&&t.target_kind==='ingest_job'&&t.target_ref?`<a class="btn" href="/master/ingest?job_id=${encodeURIComponent(t.target_ref)}">Review job artifacts, routes and delivery receipts</a>`:''}</div>`).join(''):'<div class="notice">No applied targets yet.</div>';
      $('audit').innerHTML=(p.audit||[]).length?(p.audit||[]).map(a=>`<div class="audit"><strong>${esc(a.event_type)}</strong><span>${esc(a.actor)} · ${esc(a.created_at)}</span><small>${esc(JSON.stringify(a.detail||{}))}</small></div>`).join(''):'<div class="notice">No audit entries.</div>';
      renderActions(p);
      renderReconciliation(p);
      await renderLearningThorProject(p);
    }catch(e){$('status').textContent='Plan load failed: '+e.message}
  }
  function renderReconciliation(p){
    const root=$('lt-reconciliation');
    if(!root)return;
    root.hidden=p?.migration_type!=='learning_thor';
    if(root.hidden){root.innerHTML='';return}
    const entry=(p.audit||[]).find(a=>['LEARNING_THOR_RECONCILED_COMPLETE','LEARNING_THOR_RECONCILED'].includes(a.event_type));
    if(!entry){root.innerHTML='<div class="notice">No saved reconciliation for this plan yet.</div>';return}
    const d=entry.detail||{}, s=d.summary||{};
    const counts=[
      ['Artifacts observed',s.artifacts_observed],['Artifacts expected',s.artifacts_expected],
      ['Native core complete',s.native_core_complete],['Native core incomplete',s.native_core_incomplete],
      ['Native missing',s.native_missing],['Owner review',s.owner_review],
      ['Unresolved identities',s.identity_unresolved],['Learning pending',s.learning_pending],
      ['System failures',s.system_failed],['Native domain pending',s.native_domain_pending]
    ];
    const rows=counts.map(([label,value])=>'<div class="source-item"><strong>'+esc(label)+'</strong><small>'+esc(value??'unknown')+'</small></div>').join('');
    const domainRows=Object.entries(s.native_domain_pending_by_domain||{}).sort(([a],[b])=>a.localeCompare(b)).map(([domain,count])=>'<li>'+esc(domain)+' · '+esc(count)+'</li>').join('');
    const reasons=(values,empty)=>Array.isArray(values)&&values.length?'<ul>'+values.map(v=>'<li>'+esc(v)+'</li>').join('')+'</ul>':'<p>'+esc(empty)+'</p>';
    root.innerHTML='<h3>Latest saved reconciliation</h3><p>'+esc(d.status||'UNKNOWN')+' · job '+esc(d.job_id||'unknown')+' · '+esc(entry.created_at||'unknown')+'</p>'+
      '<p>Snapshot only; use Reconcile migration to refresh. Missing values are not zero.</p>'+
      ((p.targets||[]).some(t=>t.target_kind==='ingest_job'&&t.target_ref===d.job_id)?'<p><a class="btn" href="/master/ingest?job_id='+encodeURIComponent(d.job_id)+'">Open this job in Ingest for artifact review and owner-gated reroute / retry</a></p>':'')+
      '<div class="source-list">'+rows+'</div><h4>Blocking reasons</h4>'+reasons(d.blockers,'No blockers listed in this receipt.')+
      '<h4>Owner attention</h4>'+reasons(d.attention,'No attention items listed in this receipt.')+
      (domainRows?'<h4>Pending by native domain</h4><ul>'+domainRows+'</ul>':'')+
      '<p>Native runtime: '+esc(s.native_runtime_state||'unknown')+' · latest '+esc(s.native_runtime_latest_status||'unknown')+'</p>';
  }

  function renderActions(p){
    const root=$('plan-actions');const buttons=[];
    if(p.status==='draft')buttons.push('<button class="btn primary" id="approve-plan">Approve locked hash</button>','<button class="btn" id="cancel-plan">Cancel</button>');
    if(p.status==='approved')buttons.push('<button class="btn primary" id="apply-plan">Apply migration</button>','<button class="btn" id="cancel-plan">Cancel</button>');
    if(p.status==='failed'&&p.migration_type==='learning_thor')buttons.push('<button class="btn primary" id="apply-plan">Retry ingest start</button>');
    if(['applied','failed'].includes(p.status)&&p.migration_type!=='learning_thor')buttons.push('<button class="btn" id="rollback-plan">Compensating rollback</button>');
    if(['running','applied'].includes(p.status)&&p.migration_type==='learning_thor')buttons.push('<button class="btn primary" id="reconcile-plan">Reconcile migration</button>');
    if(p.status==='running'&&p.migration_type==='learning_thor')buttons.push('<span class="good">Learning Thor ingest is running through the native pipeline.</span>');
    root.innerHTML=buttons.join('');
    if($('approve-plan'))$('approve-plan').onclick=approvePlan;
    if($('apply-plan'))$('apply-plan').onclick=applyPlan;
    if($('reconcile-plan'))$('reconcile-plan').onclick=reconcilePlan;
    if($('rollback-plan'))$('rollback-plan').onclick=rollbackPlan;
    if($('cancel-plan'))$('cancel-plan').onclick=cancelPlan;
  }
  function resolutionText(preview){
    const groups=preview?.source_label_resolutions||{};
    const rows=[];
    Object.entries(groups).forEach(([role,items])=>{
      (items||[]).forEach(item=>{
        const matches=item.matches||[];
        const names=matches.map(x=>x.display_name+' ['+x.person_id+']').join(', ');
        rows.push(`${item.source_label} → ${item.status||'unresolved'}${names?' · '+names:''}`);
      });
    });
    return rows.join(' · ')||'No source-label resolution hints available.';
  }
  function personOptions(people){
    return '<option value="">Choose Human Identity person…</option>'+(people||[]).filter(p=>String(p.status||'active').toLowerCase()==='active').map(p=>`<option value="${esc(p.person_id)}">${esc(p.display_name)} · ${esc(p.relationship_role||'person')}</option>`).join('');
  }
  async function renderLearningThorProject(p){
    const root=$('lt-project-bootstrap');
    if(!root)return;
    if(p?.migration_type!=='learning_thor'){
      root.hidden=true;
      return;
    }
    root.hidden=false;
    const project=p.bundle?.project||{};
    const ps=project.summary||{};
    const gaps=project.gaps||[];
    const bound=(p.targets||[]).find(x=>x.target_kind==='relational_project');
    $('lt-project-summary').innerHTML=`<b>${esc(project.title||'Learning Thor')}</b> · ${ps.required_source_covered??0}/${ps.required_components??0} required runtime source groups covered · ${gaps.length} source gap(s)${bound?'<br><span class="good">Bound to relational project '+esc(bound.target_ref)+'</span>':'<br><span class="warn">Canonical actor/counterpart binding still required.</span>'}`;
    $('lt-project-components').innerHTML=(project.components||[]).map(c=>{
      const impl=(c.implementation||[]).map(x=>x.split('/').pop()).join(', ');
      const cls=c.source_status==='present'?'good':(c.required_source?'bad':'warn');
      return `<div class="source-item"><strong>${esc(c.title||c.component_id)}</strong><span>${esc(c.binding_kind||'native')} → ${esc(impl||'MSC native runtime')}</span><small>${esc(c.source_artifact_count||0)} source artifact(s) · <span class="${cls}">${esc(c.source_status||'unknown')}</span>${c.owner_review_required?' · owner review gated':''}</small></div>`;
    }).join('')||'<div class="notice">No project component blueprint is available.</div>';
    try{
      const [identity,preview,projectResult,projectState]=await Promise.all([
        req('/api/identity/state'),
        post('/api/migrations/plans/'+encodeURIComponent(p.plan_id)+'/bootstrap-preview',{actor:'owner-admin'}),
        req('/api/projects/learning-thor').catch(()=>null),
        req('/api/projects/state').catch(()=>({ingest_candidates:[]}))
      ]);
      const options=personOptions(identity.people||[]);
      $('lt-actor-person').innerHTML=options;
      $('lt-counterpart-person').innerHTML=options;
      $('lt-label-resolutions').textContent=resolutionText(preview);
      const registered=projectResult?.project;
      if(registered){
        const rs=registered.summary||{};
        const people=(registered.people||[]).map(x=>esc(x.role)+' → '+esc(x.person_id)).join(' · ');
        const latestRun=(registered.runtime_runs||[])[0];
        const facets=Object.entries(rs.artifacts_by_facet||{}).sort((a,b)=>a[0].localeCompare(b[0])).map(([name,count])=>esc(name)+' '+esc(count)).join(' · ');
        $('lt-project-registry').innerHTML='<b class="good">Project Registry · '+esc(registered.project_id)+'</b> · '+esc(rs.artifacts??0)+' artifacts · '+esc(rs.people??0)+' people · '+esc(rs.components??0)+' component bindings · '+esc(rs.runtime_runs??0)+' runtime run(s)<br>relation '+esc(registered.primary_relation_id||'not bound')+(people?'<br>'+people:'')+(facets?'<br>lanes: '+facets:'')+(latestRun?'<br>latest runtime '+esc(latestRun.run_id)+' · '+esc(latestRun.status||'unknown'):'');
      }else{
        $('lt-project-registry').innerHTML=bound?'<span class="warn">Relational binding exists, but the first-class Project Registry record is not available yet.</span>':'Project Registry record will be created when the canonical Learning Thor relation is bound.';
      }
      const projectCandidates=(projectState?.ingest_candidates||[]).filter(c=>c.source_project==='Learning Thor'&&c.payload?.schema==='MSC-LEARNING-THOR-PROJECT-STATE-CANDIDATE-1.0');
      $('lt-project-state-summary').innerHTML=projectCandidates.length
        ? '<b class="warn">'+esc(projectCandidates.length)+' pending project-state candidate(s)</b> · approve only verified frozen legacy control records'
        : '<span class="good">No pending Learning Thor project-state review.</span>';
      $('lt-project-state-candidates').innerHTML=projectCandidates.length?projectCandidates.map(c=>{
        const pld=c.payload||{};
        const data=pld.data||{};
        const effective=data.as_of_local_date||data.date||pld.event_date_from_path||'date unavailable';
        return '<div class="source-item"><strong>'+esc(pld.state_kind||pld.source_schema||'Legacy project state')+'</strong><span>'+esc(c.relative_path||c.artifact_id)+'</span><small>'+esc(pld.source_schema||'unknown schema')+' · '+esc(effective)+' · frozen historical reference only</small><div class="actions"><button class="btn primary" data-project-state-approve="'+esc(c.candidate_id)+'">Approve frozen checkpoint</button><button class="btn" data-project-state-reject="'+esc(c.candidate_id)+'">Reject</button></div></div>';
      }).join(''):'';
      document.querySelectorAll('[data-project-state-approve]').forEach(b=>b.onclick=()=>reviewProjectStateCandidate(b.dataset.projectStateApprove,'approve'));
      document.querySelectorAll('[data-project-state-reject]').forEach(b=>b.onclick=()=>reviewProjectStateCandidate(b.dataset.projectStateReject,'reject'));
      const canBind=['running','applied'].includes(p.status)&&!bound;
      $('lt-bind-project').disabled=!canBind;
      $('lt-bind-project').textContent=bound?'Project already bound':canBind?'Bind Learning Thor project':'Start migration before binding project';
      const runtime=(p.targets||[]).filter(x=>x.target_kind==='relational_runtime_run').slice(-1)[0];
      const recordedStatus=String(runtime?.metadata?.status||'UNKNOWN').toUpperCase();
      const failed=['FAIL','FAILED','ERROR','BLOCKED'].includes(recordedStatus);
      const mayStart=['running','applied'].includes(p.status)&&bound&&gaps.length===0&&(!runtime||failed);
      $('lt-start-runtime').disabled=!mayStart;
      $('lt-start-runtime').textContent=failed?'Retry failed native runtime':runtime?'Recorded attempt — reconcile to verify':'Start native V2.2 runtime';
      $('lt-runtime-status').innerHTML=runtime
        ? '<span class="'+(failed?'bad':'warn')+'">Recorded runtime attempt · '+esc(runtime.target_ref)+' · '+esc(recordedStatus)+'</span> · '+(failed?'Explicit retry available when prerequisites are ready.':'Saved status is not current readback verification; reconcile migration.')
        : gaps.length
          ? '<span class="bad">Runtime bootstrap blocked by '+esc(gaps.length)+' required project source gap(s).</span>'
          : bound
            ? 'Project relation is bound. Runtime start will still fail closed if replay review/materialization is incomplete.'
            : 'Bind the canonical Learning Thor relation before runtime bootstrap.';
    }catch(e){
      $('lt-label-resolutions').textContent='Could not load Human Identity binding preview: '+e.message;
      $('lt-bind-project').disabled=true;
    }
  }
  async function bindLearningThorProject(){
    const p=state.currentPlan;
    if(!p||p.migration_type!=='learning_thor')return;
    const actorPersonId=$('lt-actor-person').value;
    const counterpartPersonId=$('lt-counterpart-person').value;
    if(!actorPersonId||!counterpartPersonId){
      $('status').textContent='Choose both canonical Human Identity people before binding Learning Thor.';
      return;
    }
    if(actorPersonId===counterpartPersonId){
      $('status').textContent='Actor and counterpart must be different canonical people.';
      return;
    }
    const actorLabel=$('lt-actor-person').selectedOptions[0]?.textContent||actorPersonId;
    const counterpartLabel=$('lt-counterpart-person').selectedOptions[0]?.textContent||counterpartPersonId;
    if(!window.confirm(`Bind Learning Thor to ${actorLabel} ↔ ${counterpartLabel}? This creates/links the relational project, but does not import historical wall values or run analytics.`))return;
    try{
      const x=await post('/api/migrations/plans/'+encodeURIComponent(p.plan_id)+'/bootstrap',{
        actor:'owner-admin',
        actor_person_id:actorPersonId,
        counterpart_person_id:counterpartPersonId
      });
      state.currentPlan=x.plan;
      await selectPlan(p.plan_id);
      $('status').textContent='Learning Thor project bound to canonical Human Identity people. Historical state and wall values were not auto-imported.';
    }catch(e){$('status').textContent='Project binding failed: '+e.message}
  }

  async function reviewProjectStateCandidate(candidateId,action){
    if(!candidateId)return;
    if(action==='approve'&&!window.confirm('Approve this verified Learning Thor control-state record as a frozen historical Project Registry checkpoint? This does not install live wall/calibration/runtime values.'))return;
    $('status').textContent='Updating Learning Thor project-state review…';
    try{
      const x=await post('/api/projects/ingest-candidates/'+encodeURIComponent(candidateId)+'/review',{
        action,
        actor:'owner-admin',
        note: action==='approve'?'Approved as frozen Learning Thor historical project state':'Rejected Learning Thor historical project state'
      });
      const m=x.candidate?.materialization||{};
      await selectPlan(state.currentPlan.plan_id);
      $('status').textContent='Project-state candidate '+action+'d'+(m.status?' · '+m.status:'')+(m.state_id?' · '+m.state_id:'')+(m.reason?' · '+m.reason:'');
    }catch(e){$('status').textContent='Project-state review failed: '+e.message}
  }

  async function startLearningThorRuntime(){
    const p=state.currentPlan;
    if(!p||p.migration_type!=='learning_thor')return;
    if(!window.confirm('Start the MSC-native V2.2 Learning Thor runtime now? This requires canonical relation binding plus cleared replay review/materialization. The runtime will use migrated evidence but will not auto-install historical wall/calibration values.'))return;
    $('lt-runtime-status').textContent='Checking migration readiness and starting native V2.2 runtime…';
    try{
      const x=await post('/api/migrations/plans/'+encodeURIComponent(p.plan_id)+'/runtime-start',{actor:'owner-admin'});
      const run=x.runtime?.run||{};
      await selectPlan(p.plan_id);
      $('status').textContent=x.ok!==true
        ? 'Runtime bootstrap not verified · '+(x.status||run.status||'UNKNOWN')+' · '+(x.detail||x.error||'Review reconciliation before retrying.')
        : x.deduplicated
          ? 'Learning Thor native runtime readback verified · '+(x.run_id||'recorded run')
          : 'Learning Thor native V2.2 runtime '+(x.status||run.status||'UNKNOWN')+' · '+(run.run_id||x.run_id||'run recorded');
    }catch(e){
      $('lt-runtime-status').textContent='Runtime bootstrap blocked: '+e.message;
      $('status').textContent='Learning Thor runtime bootstrap blocked: '+e.message;
    }
  }

  function renderSources(discovery){
    state.sources=discovery;
    const summary=discovery.summary||{};
    const roots=(discovery.roots||[]).map(r=>`${r.configured} [${r.status}]`).join(' · ')||'none configured';
    $('source-summary').innerHTML=`<b>${summary.candidates||0} candidate files</b> · ${summary.roots_scanned||0}/${summary.roots_configured||0} roots scanned · ${summary.skipped||0} excluded${summary.truncated?' · <span class="warn">TRUNCATED</span>':''}<br><span class="mono">${esc(roots)}</span>`;
    $('sources').innerHTML=(discovery.candidates||[]).length?(discovery.candidates||[]).map(s=>{
      const inspection=s.inspection||{};
      const detail=s.kind==='sqlite_database'
        ? `${inspection.table_count||0} tables · schema only · no row data`
        : s.kind==='zip_archive'
          ? `${inspection.member_count||0} archive members · not extracted`
          : inspection.schema
            ? `schema ${inspection.schema}`
            : `${inspection.status||'metadata only'}`;
      const capability=s.plan_capability==='learning_thor_package'
        ? '<b class="good">LEARNING THOR PACKAGE</b>'
        : s.plan_capability==='normalized_identity_bundle'
          ? '<b class="good">NORMALIZED IDENTITY BUNDLE</b>'
          : '<b class="warn">DISCOVERY ONLY</b>';
      return `<div class="source-item"><strong>${esc(s.relative_path)}</strong><span>${esc(s.kind)} · ${esc(detail)}</span><small>${s.size_bytes||0} bytes · hash ${esc(s.hash_status)}${s.sha256?' · '+esc(s.sha256.slice(0,16))+'…':''}</small><small>${capability}</small><div class="actions"><button class="btn" data-translate-source="${esc(s.source_id)}">Select for translation</button></div></div>`;
    }).join(''):'<div class="notice">No supported legacy candidates were found in the configured migration-source roots.</div>';
    document.querySelectorAll('[data-translate-source]').forEach(b=>b.onclick=()=>selectTranslationSource(b.dataset.translateSource));
  }
  function selectTranslationSource(sourceId){
    const candidate=(state.sources?.candidates||[]).find(x=>x.source_id===sourceId);
    if(!candidate)return;
    $('translation-source').value=sourceId;
    if(candidate.plan_capability==='learning_thor_package'){
      $('translation-mapping').value=JSON.stringify({mode:'learning_thor_package'},null,2);
    } else if(candidate.plan_capability==='normalized_identity_bundle'){
      $('translation-mapping').value=JSON.stringify({mode:'normalized_identity_bundle'},null,2);
    } else if(candidate.kind==='sqlite_database'){
      $('translation-mapping').value=JSON.stringify({
        mode:'sqlite_people_table',
        table:'',
        person_id_field:'id',
        display_name_field:'name',
        default_relationship_role:'household_member',
        assertion_fields:[]
      },null,2);
    } else {
      $('translation-mapping').value=JSON.stringify({
        mode:'json_people_list',
        people_key:'people',
        person_id_field:'id',
        display_name_field:'name',
        default_relationship_role:'household_member',
        assertion_fields:[]
      },null,2);
    }
    $('translation-title').textContent='Selected · '+candidate.relative_path;
    $('translation-summary').textContent=candidate.plan_capability==='learning_thor_package'?'Trusted Learning Thor package recognized. Preview will verify and build its migration inventory; no import occurs yet.':'Edit the explicit mapping, then preview. No import occurs during preview.';
    $('translation-bundle').value='';
    $('use-preview').disabled=true;
    state.translation=null;
  }
  async function discoverSources(){
    $('source-summary').textContent='Scanning configured migration-source roots read-only…';
    $('sources').innerHTML='';
    try{
      const x=await req('/api/migrations/sources?max_files=1000');renderSources(x);
      $('status').textContent='Source discovery complete. No imports or translations were performed.';
    }catch(e){$('source-summary').textContent='Source discovery failed: '+e.message;$('status').textContent='Source discovery failed: '+e.message}
  }

  async function previewTranslation(){
    const sourceId=$('translation-source').value.trim();
    if(!sourceId){$('translation-summary').textContent='Select a discovered source first.';return}
    let mapping;
    try{mapping=JSON.parse($('translation-mapping').value||'{}')}catch(e){$('translation-summary').textContent='Mapping JSON is invalid: '+e.message;return}
    $('translation-summary').textContent='Reading mapped source rows read-only and validating normalized bundle…';
    try{
      const x=await post('/api/migrations/translate',{source_id:sourceId,mapping});
      state.translation=x;
      const s=x.summary||{};
      $('translation-title').textContent='Preview ready · '+(x.source?.relative_path||sourceId);
      const learningThor=x.bundle?.schema==='MSC-LEARNING-THOR-MIGRATION-1.0';
      $('translation-summary').innerHTML=learningThor
        ? `<b>${s.artifacts||0} artifacts · ${(x.phases||[]).length} migration phases</b> · ${s.bytes_declared||0} declared bytes<br><span class="mono">bundle SHA-256 ${esc(x.bundle_sha256)}</span>`
        : `<b>${s.people||0} people · ${s.assertions||0} assertions</b> · ${s.rows_skipped||0} rows skipped${s.source_truncated?' · <span class="warn">SOURCE TRUNCATED BY ROW LIMIT</span>':''}<br><span class="mono">bundle SHA-256 ${esc(x.bundle_sha256)}</span>`;
      $('translation-bundle').value=JSON.stringify(x.bundle,null,2);
      $('use-preview').disabled=false;
      $('status').textContent='Translation preview ready. No migration plan or authoritative writes were created.';
    }catch(e){state.translation=null;$('translation-bundle').value='';$('use-preview').disabled=true;$('translation-summary').textContent='Translation preview failed: '+e.message}
  }
  function useTranslationPreview(){
    if(!state.translation?.bundle)return;
    $('bundle').value=JSON.stringify(state.translation.bundle,null,2);
    $('status').textContent='Preview copied into the draft-plan editor. Review it before creating a plan.';
  }

  function renderLearningThorAdapters(registry){
    const adapters=registry?.adapters||[];
    $('lt-adapter-summary').innerHTML=adapters.length
      ? '<b>'+esc(adapters.length)+' native adapters</b> · '+esc(registry.summary?.owner_review_gated??0)+' owner-review gated'
      : 'No Learning Thor native adapters registered.';
    $('lt-adapters').innerHTML=adapters.length?adapters.map(a=>{
      const scope=(a.authoritative_write_scope||[]).join(', ')||'none';
      const classes=(a.artifact_classes||[]).join(', ');
      const schemas=(a.control_schemas||[]).join(', ');
      return '<div class="source-item"><strong>'+esc(a.adapter_id)+' · '+esc(a.title)+'</strong>'+
        '<span>'+esc(a.purpose||'')+'</span>'+
        '<small>owner '+esc(a.owner)+' · writes '+esc(scope)+'</small>'+
        '<small>'+esc(a.implementation||'')+'</small>'+
        (classes?'<small>artifact classes: '+esc(classes)+'</small>':'')+
        (schemas?'<small>control schemas: '+esc(schemas)+'</small>':'')+
        '<small>'+(a.owner_review_required?'<span class="warn">OWNER REVIEW GATED</span>':'<span class="good">NATIVE</span>')+'</small></div>';
    }).join(''):'';
  }

  async function refresh(){
    $('status').textContent='Refreshing migration planner…';
    try{
      const x=await req('/api/migrations/state');state.plans=x.plans||[];state.summary=x.summary||{};
      if(state.selected&&!state.plans.some(p=>p.plan_id===state.selected))state.selected=null;
      renderMetrics();renderPlans();renderLearningThorAdapters(x.learning_thor_native_adapters);$('mode').textContent='LIVE · OWNER GATED';
      if(state.selected)await selectPlan(state.selected);
      $('status').textContent='Migration planner live. Nothing applies without explicit owner approval.';
    }catch(e){$('mode').textContent='ERROR';$('status').textContent='Migration planner unavailable: '+e.message}
  }
  async function createPlan(){
    try{
      const bundle=JSON.parse($('bundle').value);
      const x=await post('/api/migrations/plans',{bundle,actor:'owner-admin'});
      state.selected=x.plan.plan_id;await refresh();
    }catch(e){$('status').textContent='Plan creation failed: '+e.message}
  }
  async function approvePlan(){
    const p=selectedPlan();if(!p)return;
    try{await post('/api/migrations/plans/'+encodeURIComponent(p.plan_id)+'/approve',{actor:'owner-admin',expected_sha256:$('approval-hash').value.trim()});await refresh()}
    catch(e){$('status').textContent='Approval failed: '+e.message}
  }
  async function applyPlan(){
    const p=selectedPlan();if(!p||!window.confirm(p.migration_type==='learning_thor'?'Start this approved Learning Thor migration through the native ingest pipeline now?':'Apply this approved migration plan now?'))return;
    try{await post('/api/migrations/plans/'+encodeURIComponent(p.plan_id)+'/apply',{actor:'owner-admin'});await refresh()}
    catch(e){$('status').textContent='Apply failed: '+e.message}
  }
  async function reconcilePlan(){
    const p=selectedPlan();if(!p)return;
    $('status').textContent='Reconciling this Learning Thor plan against its native Ingest job…';
    try{
      const x=await post('/api/migrations/plans/'+encodeURIComponent(p.plan_id)+'/reconcile',{actor:'owner-admin'});
      const r=x.report||{};const sm=r.summary||{};
      await refresh();
      $('status').textContent=`Learning Thor reconciliation: ${r.status||'UNKNOWN'} · ${sm.artifacts_observed??0}/${sm.artifacts_expected??0} artifacts · ${sm.native_core_complete??0} native complete · ${sm.owner_review??0} ingest review · ${sm.learning_pending??0} learning review · ${sm.identity_unresolved??0} unresolved identities.`;
    }catch(e){$('status').textContent='Reconciliation failed: '+e.message}
  }

  async function rollbackPlan(){
    const p=selectedPlan();if(!p||!window.confirm('Run compensating rollback? Imported identities will be archived and imported assertions retired, not deleted.'))return;
    try{await post('/api/migrations/plans/'+encodeURIComponent(p.plan_id)+'/rollback',{actor:'owner-admin'});await refresh()}
    catch(e){$('status').textContent='Rollback failed: '+e.message}
  }
  async function cancelPlan(){
    const p=selectedPlan();if(!p)return;
    try{await post('/api/migrations/plans/'+encodeURIComponent(p.plan_id)+'/cancel',{actor:'owner-admin',note:'Cancelled from Migration Center'});await refresh()}
    catch(e){$('status').textContent='Cancel failed: '+e.message}
  }

  $('refresh').onclick=refresh;$('discover-sources').onclick=discoverSources;$('preview-translation').onclick=previewTranslation;$('use-preview').onclick=useTranslationPreview;$('create-plan').onclick=createPlan;$('lt-bind-project').onclick=bindLearningThorProject;$('lt-start-runtime').onclick=startLearningThorRuntime;refresh();
})();