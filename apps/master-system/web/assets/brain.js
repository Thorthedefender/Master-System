(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const stamp = value => { if(!value)return '—'; const d=new Date(value); return Number.isNaN(d.getTime())?String(value):d.toLocaleString(); };
  async function req(url, options={}) { const response=await fetch(url,{cache:'no-store',...options}); let payload={}; try{payload=await response.json();}catch(_){} if(!response.ok)throw new Error(payload.detail||payload.error||`${response.status} ${response.statusText}`); return payload; }
  const post=(url,body={})=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  // Discover before dispatch; a missing or incompatible catalog never triggers
  // a speculative mutation or fallback. A response mismatch is uncertain
  // completion, not evidence that the server rolled back.
  async function versionedBrainPost(route,body){
    const contracts={
      '/api/brain/cycle':['brain.cycle','native-brain-cycle-v1'],
      '/api/brain/feedback':['brain.feedback','native-brain-feedback-v1']
    };
    const expected=contracts[route];
    if(!expected)throw new Error('Unsupported cognitive contract.');
    const [capability,adapter]=expected;
    const report=await req('/api/master/compatibility');
    if(report?.schema!=='MSC-MASTER-COMPATIBILITY-1.0'||report.grants_authority!==false||
       !Array.isArray(report.items)||report.items.length>64)throw new Error('Cognitive compatibility unavailable; no request submitted.');
    const matches=report.items.filter(x=>x?.capability_id===capability&&x.route===route);
    if(matches.length!==1||matches[0].adapter!==adapter||
       !Array.isArray(matches[0].accepted_revisions)||!matches[0].accepted_revisions.includes(1))
      throw new Error('Cognitive contract revision 1 unavailable; no request submitted.');
    let result;
    try{
      result=await post(route,{...body,contract_revision:1,capability_id:capability,adapter_revision:adapter});
    }catch(error){
      throw new Error('Cognitive request did not return success. Verify recorded state before retrying: '+error.message);
    }
    const c=result?.compatibility;
    const base=result?.ok===true&&c?.schema==='MSC-MASTER-COMPATIBILITY-1.0'&&
      c.contract_revision===1&&c.capability_id===capability&&c.adapter_revision===adapter&&
      c.mode==='explicit'&&c.grants_authority===false;
    const cycle=result?.cycle;
    const shape=route==='/api/brain/cycle'?
      typeof cycle?.cycle_id==='string'&&cycle.cycle_id.length>0&&Array.isArray(cycle.candidate_plan)&&
      cycle.action?.status==='candidate_only'&&cycle.action?.may_execute===false&&
      cycle.action?.requires_human_approval===true&&cycle.action?.external_execution_performed===false:
      typeof result?.feedback_id==='string'&&result.feedback_id.length>0&&result.cycle_id===body.cycle_id;
    if(!base||!shape)throw new Error('Cognitive response contract mismatch; completion uncertain. Inspect stored state before retrying.');
    return result;
  }
  let brain=null,fabric=null,logic=null,memory=null,world=null,tasks=[],proposals=[],currentCycle=null,selectedGoal=null;

  function parseValue(raw){ const text=String(raw??'').trim(); if(!text)return ''; try{return JSON.parse(text);}catch(_){return text;} }
  function parseFacts(text){ const out={}; for(const raw of String(text||'').split(/\r?\n/)){ const line=raw.trim(); if(!line||line.startsWith('#'))continue; const i=line.indexOf('='); if(i<1)continue; const key=line.slice(0,i).trim(); if(key)out[key]=parseValue(line.slice(i+1)); } return out; }
  function setMetric(id,value,tone=''){const el=$(id);el.textContent=value;el.className=`value ${tone}`.trim();}
  function setMessage(text,tone=''){const el=$('message');el.textContent=text;el.className=`notice ${tone}`.trim();}
  function setStatus(text,tone='good'){const el=$('status');el.textContent=text;el.className=`pill ${tone}`;}

  function renderMetrics(snapshotAvailable=true){
    // A missing count is not a measured zero. Only known nonnegative
    // integer counts receive normal display values or activity styling.
    function count(id,value,activeTone=false){
      const known=snapshotAvailable&&Number.isSafeInteger(value)&&value>=0;
      setMetric(id,known?value:'Unavailable',known&&activeTone&&value>0?'ok':'');
    }
    count('m-cycles',brain?.summary?.cycles);
    count('m-feedback',brain?.summary?.feedback);
    count('m-rules',logic?.summary?.rules);
    count('m-enabled',logic?.summary?.enabled,true);
    count('m-memories',memory?.summary?.active,true);
    count('m-active',fabric?.totals?.active_fabrics,true);
  }
  function renderRules(){const rules=logic?.rules||[];$('rules').innerHTML=rules.length?rules.map(rule=>{const cond=(rule.when||[]).map(x=>`${x.fact} ${x.op} ${JSON.stringify(x.value)}`).join(' AND '),derived=Object.entries(rule.then||{}).map(([k,v])=>`${k}=${JSON.stringify(v)}`).join(' · ');return `<div class="rule ${rule.enabled?'':'disabled'}"><div class="rule-head"><div><strong>${esc(rule.name)}</strong><span>${esc(cond)}</span><small>THEN ${esc(derived)} · priority ${esc(rule.priority)}${rule.builtin?' · BUILTIN':''}</small></div><button data-toggle-rule="${esc(rule.rule_id)}" data-enabled="${rule.enabled?'1':'0'}">${rule.enabled?'Disable':'Enable'}</button></div></div>`;}).join(''):'<div class="notice">No logic rules are registered.</div>';document.querySelectorAll('[data-toggle-rule]').forEach(btn=>btn.onclick=()=>toggleRule(btn.dataset.toggleRule,btn.dataset.enabled!=='1'));}
  function renderMemories(){const q=$('memory-search').value.trim().toLowerCase();const memories=(memory?.recent||[]).filter(m=>!q||`${m.kind} ${m.subject} ${m.content} ${(m.tags||[]).join(' ')}`.toLowerCase().includes(q));$('memories').innerHTML=memories.length?memories.map(m=>`<div class="memory"><strong>${esc(m.subject)}</strong><span>[${esc(m.kind)}] ${esc(String(m.content||'').slice(0,300))}</span><small>${esc((m.tags||[]).join(' · ')||'no tags')} · importance ${Number(m.importance||0).toFixed(2)} · confidence ${Number(m.confidence||0).toFixed(2)} · accessed ${esc(m.access_count||0)}x · ${esc(stamp(m.updated_at))}</small></div>`).join(''):'<div class="notice">No Memory Fabric v2 records match this filter.</div>';}

  function renderExecutive(){
    const goals=(tasks||[]).filter(t=>t.area==='goal'&&!['done','cancelled'].includes(String(t.status||'').toLowerCase()));
    $('goals').innerHTML=goals.length?goals.map(g=>`<div class="goal-row ${selectedGoal?.id===g.id?'selected':''}" data-goal="${esc(g.id)}"><strong>${esc(g.title)}</strong><span>${esc(g.priority||'normal')} priority · ${esc(g.status||'todo')}</span><small>${esc(stamp(g.created_at))} · ${esc(g.source||'goal')}</small></div>`).join(''):'<div class="notice">No Executive goals yet.</div>';
    document.querySelectorAll('[data-goal]').forEach(el=>el.onclick=()=>{selectedGoal=goals.find(g=>g.id===el.dataset.goal)||null;if(selectedGoal){$('goal').value=selectedGoal.title;setMessage(`Goal loaded into working context: ${selectedGoal.title}`,'good');renderExecutive();}});
    const skills=(memory?.recent||[]).filter(m=>m.kind==='procedural'&&m.status==='active');
    $('skills').innerHTML=skills.length?skills.slice(0,18).map(s=>`<div class="skill-row"><strong>${esc(s.subject)}</strong><span>${esc(String(s.content||'').slice(0,220))}${String(s.content||'').length>220?'…':''}</span><small>${esc((s.tags||[]).join(' · ')||'procedure')} · confidence ${Math.round(Number(s.confidence||0)*100)}%</small></div>`).join(''):'<div class="notice">No procedural skills stored yet. Add one here or in Memory Fabric.</div>';
    const execProposals=(proposals||[]).filter(p=>String(p.target||'').startsWith('goal:')||String(p.target||'').startsWith('cycle:')).slice(0,16);
    $('executive-proposals').innerHTML=execProposals.length?execProposals.map(p=>`<div class="proposal-row"><strong>${esc(p.title)}</strong><span>${esc(String(p.summary||'').slice(0,300))}${String(p.summary||'').length>300?'…':''}</span><small>${esc(p.status||'draft')} · risk ${esc(p.risk||'unknown')} · ${esc(stamp(p.created_at))}</small></div>`).join(''):'<div class="notice">No candidate plans have been saved into owner review yet.</div>';
  }

  function renderRecent(){
    const rows=brain?.recent, panel=$('recent-cycles');
    const focused=document.activeElement;
    const previousId=focused?.dataset?.cycle&&panel.contains(focused)?focused.dataset.cycle:null;
    const restoreFocus=items=>{
      if(!previousId)return;
      const prior=Array.from(items).find(el=>el.dataset.cycle===previousId);
      (prior||panel).focus({preventScroll:true});
    };
    if(!Array.isArray(rows)){
      panel.innerHTML='<div class="notice">Stored cycle history unavailable.</div>';
      restoreFocus([]);
      return;
    }
    const counts=new Map();
    for(const row of rows){
      if(typeof row?.cycle_id==='string'&&row.cycle_id.trim())
        counts.set(row.cycle_id,(counts.get(row.cycle_id)||0)+1);
    }
    const valid=rows.filter(c=>typeof c?.cycle_id==='string'&&c.cycle_id.trim()&&counts.get(c.cycle_id)===1);
    const incomplete=valid.length!==rows.length?'<div class="notice">Some stored cycle entries unavailable.</div>':'';
    const list=valid.map(c=>`<button type="button" class="recent-cycle" data-cycle="${esc(c.cycle_id)}"><span class="recent-cycle-text"><strong>${esc(typeof c.goal==='string'?c.goal:'Stored cycle')}</strong><span>${esc(c.created_at?stamp(c.created_at):'timestamp unavailable')} · confidence ${reportedPercent(c.confidence)} · ${reportedCount(c.memory_recall?.count)} memories · ${reportedCount(Array.isArray(c.world_context?.relevant_entities)?c.world_context.relevant_entities.length:undefined)} world entities · ${reportedCount(Array.isArray(c.risks)?c.risks.length:undefined)} risk note(s)</span></span><b>TRACE →</b></button>`).join('');
    panel.innerHTML=rows.length?incomplete+list:'<div class="notice">No stored cycles yet.</div>';
    const controls=panel.querySelectorAll('[data-cycle]');
    controls.forEach(el=>el.onclick=()=>renderStoredCycle(el.dataset.cycle));
    restoreFocus(controls);
  }
  function renderTrace(trace=[]){$('trace').innerHTML=trace.length?trace.map((x,i)=>`<div class="trace-row"><div class="trace-num">${i+1}</div><div><strong>${esc(x.detail)}</strong><span>${esc(x.source)} → ${esc(x.target)} · strength ${Number(x.strength||0).toFixed(2)}</span></div><em>${esc(x.phase)}</em></div>`).join(''):'<div class="notice">No trace available.</div>';lightPipeline(trace);}

  // Display predicates only; these labels never grant execution authority.
  function reportedPercent(value){
    return typeof value==='number'&&Number.isFinite(value)&&value>=0&&value<=1?Math.round(value*100)+'%':'unavailable';
  }
  function reportedCount(value){
    return Number.isSafeInteger(value)&&value>=0?String(value):'unavailable';
  }
  function reportedApproval(value){
    return value===true?'YES (reported)':value===false?'NO (reported)':'UNKNOWN';
  }
  function findUniqueStoredCycle(id){
    if(!Array.isArray(brain?.recent)||typeof id!=='string'||!id.trim())return null;
    const matches=brain.recent.filter(row=>row?.cycle_id===id);
    return matches.length===1?matches[0]:null;
  }
  function renderCycle(cycle){
    currentCycle=cycle;$('save-plan').disabled=!(cycle.candidate_plan||[]).length;renderTrace(cycle.trace||[]);
    const differentiated=cycle.memory_recall?.items||[],worldEntities=cycle.world_context?.relevant_entities||[],worldSummary=cycle.world_context?.summary||{},associations=cycle.associative_reasoning?.associations||[],fired=cycle.logic?.trace||[];
    const plan=(cycle.candidate_plan||[]).map((x,i)=>`<div class="output-card"><strong>${i+1}. ${esc(x)}</strong></div>`).join('');
    const risks=!Array.isArray(cycle.risks)?'<div class="output-card risk"><strong>Risk observations unavailable</strong><span>This is not evidence of safety.</span></div>':cycle.risks.length?cycle.risks.map(x=>`<div class="output-card risk"><strong>Risk / uncertainty</strong><span>${esc(x)}</span></div>`).join(''):'<div class="output-card"><strong>No explicit risk flags from this pass</strong><span>This does not mean risk is zero; it means no current rule/observation raised one.</span></div>';
    const memoryV2=differentiated.slice(0,6).map(x=>`<div class="output-card"><strong>${esc(x.kind)} memory · ${esc(x.subject)}</strong><span>retrieval ${Number(x.retrieval_score||0).toFixed(3)} · confidence ${Number(x.confidence||0).toFixed(2)} · ${esc(String(x.content||'').slice(0,220))}</span></div>`).join('');
    const worldEvidence=worldEntities.slice(0,6).map(x=>`<div class="output-card"><strong>${esc(x.kind)} · ${esc(x.name)}</strong><span>${esc(JSON.stringify(x.state||{}).slice(0,260))} · confidence ${Number(x.confidence||0).toFixed(2)} · salience ${Number(x.salience||0).toFixed(2)}</span></div>`).join('');
    const associative=associations.slice(0,4).map(x=>`<div class="output-card"><strong>Associative memory · ${esc(x.subject)}</strong><span>score ${Number(x.score||0).toFixed(3)} · ${esc(String(x.content||'').slice(0,220))}</span></div>`).join('');
    const rules=fired.map(x=>`<div class="output-card"><strong>Rule fired · ${esc(x.name)}</strong><span>${esc(Object.entries(x.derived||{}).map(([k,v])=>`${k}=${JSON.stringify(v)}`).join(' · ')||'matched with no new fact')}</span></div>`).join('');
    const worldHeader=`<div class="output-card"><strong>World Model · read-only evidence</strong><span>${reportedCount(worldSummary.entities)} entities · ${reportedCount(worldSummary.relations)} relations · ${reportedCount(worldSummary.open_predictions)} open predictions · average prediction error ${reportedPercent(worldSummary.average_prediction_error)} · mutated by cycle: ${cycle.world_state_mutated===true?'YES':cycle.world_state_mutated===false?'NO':'UNKNOWN'}</span></div>`;
    $('cycle-output').innerHTML=`<div class="output-card goodbox"><strong>Cycle ${esc(cycle.cycle_id.slice(0,12))} · confidence ${reportedPercent(cycle.confidence)}</strong><span>Action state: ${esc(typeof cycle.action?.status==='string'?cycle.action.status:'unavailable')} · executable: NO · approval required: ${reportedApproval(cycle.action?.requires_human_approval)}</span></div>${risks}<div id="decision-timeline-live">${renderDecisionTimeline(cycle.decision_timeline)}</div><div class="label">Candidate plan</div>${plan}<div class="label">World Model evidence</div>${worldHeader}${worldEvidence||'<div class="output-card"><span>No relevant world entities are stored yet.</span></div>'}<div class="label">Memory Fabric v2 recall</div>${memoryV2||'<div class="output-card"><span>No differentiated memory matched this goal yet.</span></div>'}<div class="label">Associative fabric recall</div>${associative||'<div class="output-card"><span>No legacy associative memory matched this goal.</span></div>'}<div class="label">Logic trace</div>${rules||'<div class="output-card"><span>No rule derived a new fact.</span></div>'}`;
    $('feedback-box').classList.remove('hidden');
  }
  function renderDecisionTimeline(t){
    const allowed=['cancelled','corrected','superseded','denied','paused','expired','source_withdrawn','reconciliation_held','deferred','review_held'];
    const label='<div class="label">Decision timeline · local review state</div>';
    if(t?.schema!=='MSC-DECISION-TIMELINE-1.0'||t.current_local_snapshot!==true||
       t.execution_allowed!==false||t.actual_outcome_verified!==false||!allowed.includes(t.status)||
       t.local_snapshot_atomic!==true||t.current_source_revalidated!==false||t.reviewer_authenticated_now!==false||
       ![t.review_record_count,t.configured_unexpired_review_count,t.revoked_review_count].every(n=>Number.isInteger(n)&&n>=0&&n<=64)||
       t.configured_unexpired_review_count+t.revoked_review_count>t.review_record_count||
       !Array.isArray(t.steps)||t.steps.length<1||t.steps.length>32||t.grants_authority!==false||t.native_verified_completed_count!==0||
       !t.steps.every((s,i)=>s?.number===i+1&&typeof s.mandatory==='boolean'&&['reconciliation_held','not_verified'].includes(s.status)&&Array.isArray(s.prerequisites)&&new Set(s.prerequisites).size===s.prerequisites.length&&s.prerequisites.every(n=>Number.isInteger(n)&&n>=1&&n<s.number)))
      return label+'<div class="output-card risk"><strong>HOLD · current decision status unavailable</strong><span>Historical candidate is not proof of current approval or completion.</span></div>';
    const sourceStatus=['withdrawn','no_local_withdrawal_detected','unavailable'].includes(t.local_source_withdrawal_status)?t.local_source_withdrawal_status.replaceAll('_',' '):'unavailable';
    // Display only the known, redacted status vocabulary. Unknown fields do
    // not become approval or completion evidence.
    const exactRevision=typeof t.revision_sha256==='string'&&/^[0-9a-f]{64}$/.test(t.revision_sha256)?t.revision_sha256:null;
    const revision=exactRevision?exactRevision.slice(0,16):'unavailable';
    const revisionDetails=exactRevision?`<details><summary>Full reported revision SHA-256</summary><code style="overflow-wrap:anywhere">${esc(exactRevision)}</code><span>Reported local revision only; not an approval or outcome receipt.</span></details>`:'';
    const mandatory=t.steps.filter(s=>s.mandatory).length;
    const holds=t.steps.filter(s=>s.status==='reconciliation_held').length;
    const dependencySummary=`Recorded steps: ${t.steps.length} · mandatory: ${mandatory} · optional: ${t.steps.length-mandatory} · reconciliation holds: ${holds}`;
    const validity=['not_yet_valid','expired','within_window','explicit_plan_missing','unknown'].includes(t.validity)?t.validity.replaceAll('_',' '):'unavailable';
    const queue=t.deferred_status===null?'none recorded':['waiting','expired','review_requested','superseded'].includes(t.deferred_status)?t.deferred_status.replaceAll('_',' '):'unavailable';
    const pause=t.pause_generation===null?'none recorded':Number.isSafeInteger(t.pause_generation)&&t.pause_generation>=0?String(t.pause_generation):'unavailable';
    const f=t.feedback_inventory;
    const feedbackText=f?.status==='local_inventory_verified'&&f.native_outcome_verified===false&&f.policy_changed===false&&['caller_reports','native_projection_observations','review_adjustment_proposals'].every(k=>Number.isInteger(f[k])&&f[k]>=0&&f[k]<=128)?`Unverified caller reports: ${esc(f.caller_reports)} · native projection observations: ${esc(f.native_projection_observations)} · review-only adjustment proposals: ${esc(f.review_adjustment_proposals)}. No policy change.`:'Feedback inventory unavailable or exceeds review budget.';
    const steps=t.steps.map(s=>`<div class="output-card"><strong>Step ${esc(s.number)} · ${s.mandatory?'mandatory':'optional'}</strong><span>Prerequisites: ${esc((Array.isArray(s.prerequisites)?s.prerequisites:[]).join(', ')||'none')} · ${esc(s.status.replaceAll('_',' '))}</span></div>`).join('');
    return label+`<div class="output-card risk"><strong>HOLD · ${esc(t.status.replaceAll('_',' '))}</strong><span>Revision ${esc(revision)} · proposal validity ${esc(validity)}</span>${revisionDetails}<span>${esc(dependencySummary)}</span><span>Deferred queue: ${esc(queue)} · pause generation: ${esc(pause)}</span><span>Recorded review receipts: ${esc(t.review_record_count)} · matching unexpired non-revoked configured grants: ${esc(t.configured_unexpired_review_count)} · revoked receipts: ${esc(t.revoked_review_count??'unknown')}. Current reviewer not authenticated; live sources not revalidated. Verified native completion: 0. Execution not authorized.</span><span>Local withdrawal registry: ${esc(sourceStatus)}.</span><span>${feedbackText}</span></div>`+steps;
  }
  function renderStoredCycle(id){const c=findUniqueStoredCycle(id);if(!c)return;currentCycle={...c};$('save-plan').disabled=true;renderTrace(c.trace||[]);const worldSummary=c.world_context?.summary||{};$('cycle-output').innerHTML=`<div class="output-card"><strong>${esc(c.goal)}</strong><span>Stored cycle · ${esc(stamp(c.created_at))} · confidence ${reportedPercent(c.confidence)} · Memory v2 recall ${reportedCount(c.memory_recall?.count)} · world entities ${reportedCount(Array.isArray(c.world_context?.relevant_entities)?c.world_context.relevant_entities.length:undefined)} · model error ${reportedPercent(worldSummary.average_prediction_error)}</span></div>${(c.risks||[]).map(x=>`<div class="output-card risk"><strong>Risk / uncertainty</strong><span>${esc(x)}</span></div>`).join('')}<div id="decision-timeline-live">${renderDecisionTimeline(c.decision_timeline)}</div>`;$('feedback-box').classList.remove('hidden');}

  let refreshGeneration=0;
  async function refresh({quiet=false}={}){const generation=++refreshGeneration;try{if(!quiet)setMessage('Refreshing Brain Center…');const results=await Promise.all([req('/api/brain/state'),req('/api/logic/state'),req('/api/fabric/state?event_limit=30&memory_limit=40'),req('/api/memory/state?limit=100'),req('/api/world/state?limit=30'),req('/api/master/tasks'),req('/api/master/proposals')]);if(generation!==refreshGeneration)return;[brain,logic,fabric,memory,world]=results.slice(0,5);tasks=results[5]?.items||[];proposals=results[6]?.items||[];renderMetrics();renderRules();renderMemories();renderRecent();renderExecutive();if(currentCycle?.cycle_id){const latest=findUniqueStoredCycle(currentCycle.cycle_id);const panel=$('decision-timeline-live');if(panel)panel.innerHTML=renderDecisionTimeline(latest?.decision_timeline);}setStatus('ONLINE','good');if(!quiet)setMessage(`Brain Center online · ${brain.summary.cycles} cycles · ${logic.summary.enabled} rules · ${memory.summary.active} memories · ${world.summary.entities} world entities · ${tasks.filter(t=>t.area==='goal'&&!['done','cancelled'].includes(String(t.status).toLowerCase())).length} active goals.`,'good');}catch(error){if(generation!==refreshGeneration)return;renderMetrics(false);const panel=$('decision-timeline-live');if(panel)panel.innerHTML=renderDecisionTimeline(null);setStatus('OFFLINE','bad');setMessage(`Brain Center unavailable: ${error.message}`,'bad');}}
  async function runCycle(){const goal=$('goal').value.trim();if(!goal){setMessage('A goal is required before running a cognitive cycle.','warn');return;}const observations=parseFacts($('observations').value),constraints=$('constraints').value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);$('run-cycle').disabled=true;$('save-plan').disabled=true;setMessage('Running bounded cognitive cycle with memory + read-only world evidence…');document.querySelectorAll('.phase').forEach(x=>x.classList.remove('active'));try{const result=await versionedBrainPost('/api/brain/cycle',{goal,observations,constraints});renderCycle(result.cycle);await refresh({quiet:true});setMessage('Cognitive cycle complete. Candidate planning state is ready for owner review; nothing executed.','good');}catch(error){setMessage(`Cycle failed: ${error.message}`,'bad');}finally{$('run-cycle').disabled=false;}}
  async function submitFeedback(){if(!currentCycle?.cycle_id){setMessage('Run or select a cycle before teaching from an outcome.','warn');return;}const outcome=$('feedback-outcome').value.trim();if(!outcome){setMessage('Outcome is required for feedback.','warn');return;}$('submit-feedback').disabled=true;try{const result=await versionedBrainPost('/api/brain/feedback',{cycle_id:currentCycle.cycle_id,outcome,score:Number($('feedback-score').value),notes:$('feedback-notes').value.trim()});$('feedback-outcome').value='';$('feedback-notes').value='';await refresh({quiet:true});setMessage(result.decision_feedback?'Feedback recorded for review only; no automatic learning or policy adjustment.':`Outcome recorded. Memory Fabric v2 episode ${String(result.memory_v2_id||'').slice(0,12)||'unavailable'}.`,'good');}catch(error){setMessage(`Feedback failed: ${error.message}`,'bad');}finally{$('submit-feedback').disabled=false;}}
  async function createGoal(){const title=$('goal-title').value.trim();if(!title){setMessage('Goal title is required.','warn');return;}$('create-goal').disabled=true;try{const result=await post('/api/master/tasks',{title,area:'goal',status:'todo',priority:$('goal-priority').value,source:'executive-ui'});$('goal-title').value='';selectedGoal=result.item||null;if(selectedGoal)$('goal').value=selectedGoal.title;await refresh({quiet:true});setMessage('Goal stored in Master’s durable task ledger and loaded into working context.','good');}catch(error){setMessage(`Goal creation failed: ${error.message}`,'bad');}finally{$('create-goal').disabled=false;}}
  async function createSkill(){const name=$('skill-name').value.trim(),content=$('skill-content').value.trim();if(!name||!content){setMessage('Skill name and procedure are required.','warn');return;}$('create-skill').disabled=true;try{await post('/api/memory/encode',{kind:'procedural',subject:name,content,tags:$('skill-tags').value.split(',').map(x=>x.trim()).filter(Boolean),importance:0.78,confidence:0.85,source_kind:'executive-skill-ui'});$('skill-name').value='';$('skill-content').value='';$('skill-tags').value='';await refresh({quiet:true});setMessage('Procedural skill stored in Memory Fabric v2. Related future goals can retrieve it during planning.','good');}catch(error){setMessage(`Skill storage failed: ${error.message}`,'bad');}finally{$('create-skill').disabled=false;}}
  async function savePlan(){if(!currentCycle?.cycle_id||(currentCycle.candidate_plan||[]).length===0){setMessage('Run a fresh cognitive cycle before saving a candidate plan.','warn');return;}$('save-plan').disabled=true;const title=`Plan: ${selectedGoal?.title||currentCycle.goal}`,summary=[`Cycle ${currentCycle.cycle_id}`,`Confidence: ${Math.round(Number(currentCycle.confidence||0)*100)}%`,'','Candidate steps:',...(currentCycle.candidate_plan||[]).map((x,i)=>`${i+1}. ${x}`),'','Risks / uncertainty:',...((currentCycle.risks||[]).length?currentCycle.risks:['No explicit risk notes from this pass.']),'','Boundary: candidate proposal only; no external execution performed.'].join('\n').slice(0,4900);try{await post('/api/master/proposals',{title,summary,risk:(currentCycle.risks||[]).length?'review':'normal',target:selectedGoal?`goal:${selectedGoal.id}`:`cycle:${currentCycle.cycle_id}`});await refresh({quiet:true});setMessage('Candidate plan saved as a draft proposal in the owner-review lane. It was not approved or executed.','good');}catch(error){setMessage(`Could not save candidate plan: ${error.message}`,'bad');}finally{$('save-plan').disabled=false;}}
  async function toggleRule(ruleId,enabled){try{await post('/api/logic/rules/toggle',{rule_id:ruleId,enabled});await refresh({quiet:true});setMessage(`Logic rule ${enabled?'enabled':'disabled'}.`,'good');}catch(error){setMessage(`Rule update failed: ${error.message}`,'bad');}}
  async function addRule(){const name=$('rule-name').value.trim(),fact=$('rule-fact').value.trim(),op=$('rule-op').value,then=parseFacts($('rule-then').value);if(!name||!fact||!Object.keys(then).length){setMessage('Rule name, fact, and at least one derived fact are required.','warn');return;}const value=parseValue($('rule-value').value);$('add-rule').disabled=true;try{await post('/api/logic/rules',{name,priority:Number($('rule-priority').value||50),when:[{fact,op,value}],then,notes:$('rule-notes').value.trim()});$('rule-name').value='';$('rule-fact').value='';$('rule-value').value='';$('rule-then').value='';$('rule-notes').value='';await refresh({quiet:true});setMessage('Logic rule added. It will participate in the next cognitive cycle.','good');}catch(error){setMessage(`Rule creation failed: ${error.message}`,'bad');}finally{$('add-rule').disabled=false;}}

  $('refresh').onclick=()=>refresh();$('run-cycle').onclick=runCycle;$('submit-feedback').onclick=submitFeedback;$('add-rule').onclick=addRule;$('memory-search').oninput=renderMemories;$('create-goal').onclick=createGoal;$('create-skill').onclick=createSkill;$('save-plan').onclick=savePlan;
  refresh();
})();
