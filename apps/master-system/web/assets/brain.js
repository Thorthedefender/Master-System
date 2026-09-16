(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const stamp = value => { if(!value)return '—'; const d=new Date(value); return Number.isNaN(d.getTime())?String(value):d.toLocaleString(); };
  async function req(url, options={}) { const response=await fetch(url,{cache:'no-store',...options}); let payload={}; try{payload=await response.json();}catch(_){} if(!response.ok)throw new Error(payload.detail||payload.error||`${response.status} ${response.statusText}`); return payload; }
  const post=(url,body={})=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  let brain=null,fabric=null,logic=null,memory=null,world=null,currentCycle=null;

  function parseValue(raw){ const text=String(raw??'').trim(); if(!text)return ''; try{return JSON.parse(text);}catch(_){return text;} }
  function parseFacts(text){ const out={}; for(const raw of String(text||'').split(/\r?\n/)){ const line=raw.trim(); if(!line||line.startsWith('#'))continue; const i=line.indexOf('='); if(i<1)continue; const key=line.slice(0,i).trim(); if(key)out[key]=parseValue(line.slice(i+1)); } return out; }
  function setMetric(id,value,tone=''){const el=$(id);el.textContent=value;el.className=`value ${tone}`.trim();}
  function setMessage(text,tone=''){const el=$('message');el.textContent=text;el.className=`notice ${tone}`.trim();}
  function setStatus(text,tone='good'){const el=$('status');el.textContent=text;el.className=`pill ${tone}`;}

  function renderMetrics(){
    setMetric('m-cycles',brain?.summary?.cycles??0);
    setMetric('m-feedback',brain?.summary?.feedback??0);
    setMetric('m-rules',logic?.summary?.rules??0);
    setMetric('m-enabled',logic?.summary?.enabled??0,'ok');
    setMetric('m-memories',memory?.summary?.active??0,(memory?.summary?.active||0)?'ok':'');
    setMetric('m-active',fabric?.totals?.active_fabrics??0,(fabric?.totals?.active_fabrics||0)?'ok':'');
  }

  function renderRules(){
    const rules=logic?.rules||[];
    $('rules').innerHTML=rules.length?rules.map(rule=>{
      const cond=(rule.when||[]).map(x=>`${x.fact} ${x.op} ${JSON.stringify(x.value)}`).join(' AND ');
      const derived=Object.entries(rule.then||{}).map(([k,v])=>`${k}=${JSON.stringify(v)}`).join(' · ');
      return `<div class="rule ${rule.enabled?'':'disabled'}"><div class="rule-head"><div><strong>${esc(rule.name)}</strong><span>${esc(cond)}</span><small>THEN ${esc(derived)} · priority ${esc(rule.priority)}${rule.builtin?' · BUILTIN':''}</small></div><button data-toggle-rule="${esc(rule.rule_id)}" data-enabled="${rule.enabled?'1':'0'}">${rule.enabled?'Disable':'Enable'}</button></div></div>`;
    }).join(''):'<div class="notice">No logic rules are registered.</div>';
    document.querySelectorAll('[data-toggle-rule]').forEach(btn=>btn.onclick=()=>toggleRule(btn.dataset.toggleRule,btn.dataset.enabled!=='1'));
  }

  function renderMemories(){
    const q=$('memory-search').value.trim().toLowerCase();
    const memories=(memory?.recent||[]).filter(m=>!q||`${m.kind} ${m.subject} ${m.content} ${(m.tags||[]).join(' ')}`.toLowerCase().includes(q));
    $('memories').innerHTML=memories.length?memories.map(m=>`<div class="memory"><strong>${esc(m.subject)}</strong><span>[${esc(m.kind)}] ${esc(String(m.content||'').slice(0,300))}</span><small>${esc((m.tags||[]).join(' · ')||'no tags')} · importance ${Number(m.importance||0).toFixed(2)} · confidence ${Number(m.confidence||0).toFixed(2)} · accessed ${esc(m.access_count||0)}x · ${esc(stamp(m.updated_at))}</small></div>`).join(''):'<div class="notice">No Memory Fabric v2 records match this filter.</div>';
  }

  function renderRecent(){
    const rows=brain?.recent||[];
    $('recent-cycles').innerHTML=rows.length?rows.map(c=>`<div class="recent-cycle" data-cycle="${esc(c.cycle_id)}"><div><strong>${esc(c.goal)}</strong><span>${esc(stamp(c.created_at))} · confidence ${Math.round(Number(c.confidence||0)*100)}% · ${Number(c.memory_recall?.count||0)} memories · ${Number(c.world_context?.relevant_entities?.length||0)} world entities · ${(c.risks||[]).length} risk note(s)</span></div><b>TRACE →</b></div>`).join(''):'<div class="notice">No stored cycles yet.</div>';
    document.querySelectorAll('[data-cycle]').forEach(el=>el.onclick=()=>renderStoredCycle(el.dataset.cycle));
  }

  function lightPipeline(trace=[]){
    document.querySelectorAll('.phase').forEach(x=>x.classList.remove('active'));
    const phases=new Set(trace.map(x=>x.phase));
    for(const phase of phases)document.querySelector(`.phase[data-phase="${CSS.escape(phase)}"]`)?.classList.add('active');
  }

  function renderTrace(trace=[]){
    $('trace').innerHTML=trace.length?trace.map((x,i)=>`<div class="trace-row"><div class="trace-num">${i+1}</div><div><strong>${esc(x.detail)}</strong><span>${esc(x.source)} → ${esc(x.target)} · strength ${Number(x.strength||0).toFixed(2)}</span></div><em>${esc(x.phase)}</em></div>`).join(''):'<div class="notice">No trace available.</div>';
    lightPipeline(trace);
  }

  function renderCycle(cycle){
    currentCycle=cycle;
    renderTrace(cycle.trace||[]);
    const differentiated=cycle.memory_recall?.items||[];
    const worldEntities=cycle.world_context?.relevant_entities||[];
    const worldSummary=cycle.world_context?.summary||{};
    const associations=cycle.associative_reasoning?.associations||[];
    const fired=cycle.logic?.trace||[];
    const plan=(cycle.candidate_plan||[]).map((x,i)=>`<div class="output-card"><strong>${i+1}. ${esc(x)}</strong></div>`).join('');
    const risks=(cycle.risks||[]).length?(cycle.risks||[]).map(x=>`<div class="output-card risk"><strong>Risk / uncertainty</strong><span>${esc(x)}</span></div>`).join(''):'<div class="output-card goodbox"><strong>No explicit risk flags from this pass</strong><span>This does not mean risk is zero; it means no current rule/observation raised one.</span></div>';
    const memoryV2=differentiated.slice(0,6).map(x=>`<div class="output-card"><strong>${esc(x.kind)} memory · ${esc(x.subject)}</strong><span>retrieval ${Number(x.retrieval_score||0).toFixed(3)} · confidence ${Number(x.confidence||0).toFixed(2)} · ${esc(String(x.content||'').slice(0,220))}</span></div>`).join('');
    const worldEvidence=worldEntities.slice(0,6).map(x=>`<div class="output-card"><strong>${esc(x.kind)} · ${esc(x.name)}</strong><span>${esc(JSON.stringify(x.state||{}).slice(0,260))} · confidence ${Number(x.confidence||0).toFixed(2)} · salience ${Number(x.salience||0).toFixed(2)}</span></div>`).join('');
    const associative=associations.slice(0,4).map(x=>`<div class="output-card"><strong>Associative memory · ${esc(x.subject)}</strong><span>score ${Number(x.score||0).toFixed(3)} · ${esc(String(x.content||'').slice(0,220))}</span></div>`).join('');
    const rules=fired.map(x=>`<div class="output-card"><strong>Rule fired · ${esc(x.name)}</strong><span>${esc(Object.entries(x.derived||{}).map(([k,v])=>`${k}=${JSON.stringify(v)}`).join(' · ')||'matched with no new fact')}</span></div>`).join('');
    const worldHeader=`<div class="output-card"><strong>World Model · read-only evidence</strong><span>${Number(worldSummary.entities||0)} entities · ${Number(worldSummary.relations||0)} relations · ${Number(worldSummary.open_predictions||0)} open predictions · average prediction error ${Math.round(Number(worldSummary.average_prediction_error||0)*100)}% · mutated by cycle: ${cycle.world_state_mutated?'YES':'NO'}</span></div>`;
    $('cycle-output').innerHTML=`<div class="output-card goodbox"><strong>Cycle ${esc(cycle.cycle_id.slice(0,12))} · confidence ${Math.round(Number(cycle.confidence||0)*100)}%</strong><span>Action state: ${esc(cycle.action?.status||'candidate_only')} · executable: NO · approval required: ${cycle.action?.requires_human_approval?'YES':'NO'}</span></div>${risks}<div class="label">Candidate plan</div>${plan}<div class="label">World Model evidence</div>${worldHeader}${worldEvidence||'<div class="output-card"><span>No relevant world entities are stored yet.</span></div>'}<div class="label">Memory Fabric v2 recall</div>${memoryV2||'<div class="output-card"><span>No differentiated memory matched this goal yet.</span></div>'}<div class="label">Associative fabric recall</div>${associative||'<div class="output-card"><span>No legacy associative memory matched this goal.</span></div>'}<div class="label">Logic trace</div>${rules||'<div class="output-card"><span>No rule derived a new fact.</span></div>'}`;
    $('feedback-box').classList.remove('hidden');
  }

  function renderStoredCycle(id){
    const c=(brain?.recent||[]).find(x=>x.cycle_id===id); if(!c)return;
    currentCycle={...c}; renderTrace(c.trace||[]);
    const worldSummary=c.world_context?.summary||{};
    $('cycle-output').innerHTML=`<div class="output-card"><strong>${esc(c.goal)}</strong><span>Stored cycle · ${esc(stamp(c.created_at))} · confidence ${Math.round(Number(c.confidence||0)*100)}% · Memory v2 recall ${Number(c.memory_recall?.count||0)} · world entities ${Number(c.world_context?.relevant_entities?.length||0)} · model error ${Math.round(Number(worldSummary.average_prediction_error||0)*100)}%</span></div>${(c.risks||[]).map(x=>`<div class="output-card risk"><strong>Risk / uncertainty</strong><span>${esc(x)}</span></div>`).join('')}`;
    $('feedback-box').classList.remove('hidden');
  }

  async function refresh({quiet=false}={}){
    try{
      if(!quiet)setMessage('Refreshing Brain Center…');
      const results=await Promise.all([req('/api/brain/state'),req('/api/logic/state'),req('/api/fabric/state?event_limit=30&memory_limit=40'),req('/api/memory/state?limit=100'),req('/api/world/state?limit=30')]);
      [brain,logic,fabric,memory,world]=results;
      renderMetrics();renderRules();renderMemories();renderRecent();setStatus('ONLINE','good');
      if(!quiet)setMessage(`Brain Center online · ${brain.summary.cycles} cycles · ${logic.summary.enabled} enabled rules · ${memory.summary.active} memories · ${world.summary.entities} world entities · ${world.summary.open_predictions} open predictions.`,'good');
    }catch(error){setStatus('OFFLINE','bad');setMessage(`Brain Center unavailable: ${error.message}`,'bad');}
  }

  async function runCycle(){
    const goal=$('goal').value.trim(); if(!goal){setMessage('A goal is required before running a cognitive cycle.','warn');return;}
    const observations=parseFacts($('observations').value),constraints=$('constraints').value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
    $('run-cycle').disabled=true;setMessage('Running bounded cognitive cycle with differentiated memory + read-only world evidence…');document.querySelectorAll('.phase').forEach(x=>x.classList.remove('active'));
    try{const result=await post('/api/brain/cycle',{goal,observations,constraints});renderCycle(result.cycle);await refresh({quiet:true});setMessage('Cognitive cycle complete. Memory and World Model evidence influenced reasoning; world state and external systems were not mutated.','good');}catch(error){setMessage(`Cycle failed: ${error.message}`,'bad');}finally{$('run-cycle').disabled=false;}
  }

  async function submitFeedback(){
    if(!currentCycle?.cycle_id){setMessage('Run or select a cycle before teaching from an outcome.','warn');return;}
    const outcome=$('feedback-outcome').value.trim(); if(!outcome){setMessage('Outcome is required for feedback.','warn');return;}
    $('submit-feedback').disabled=true;
    try{const result=await post('/api/brain/feedback',{cycle_id:currentCycle.cycle_id,outcome,score:Number($('feedback-score').value),notes:$('feedback-notes').value.trim()});$('feedback-outcome').value='';$('feedback-notes').value='';await refresh({quiet:true});setMessage(`Outcome learned. Memory Fabric v2 episode ${String(result.memory_v2_id||'').slice(0,12)||'created'} now participates in future recall.`,'good');}catch(error){setMessage(`Feedback failed: ${error.message}`,'bad');}finally{$('submit-feedback').disabled=false;}
  }

  async function toggleRule(ruleId,enabled){
    try{await post('/api/logic/rules/toggle',{rule_id:ruleId,enabled});await refresh({quiet:true});setMessage(`Logic rule ${enabled?'enabled':'disabled'}.`,'good');}catch(error){setMessage(`Rule update failed: ${error.message}`,'bad');}
  }

  async function addRule(){
    const name=$('rule-name').value.trim(),fact=$('rule-fact').value.trim(),op=$('rule-op').value,then=parseFacts($('rule-then').value);
    if(!name||!fact||!Object.keys(then).length){setMessage('Rule name, fact, and at least one derived fact are required.','warn');return;}
    const value=parseValue($('rule-value').value);
    $('add-rule').disabled=true;
    try{await post('/api/logic/rules',{name,priority:Number($('rule-priority').value||50),when:[{fact,op,value}],then,notes:$('rule-notes').value.trim()});$('rule-name').value='';$('rule-fact').value='';$('rule-value').value='';$('rule-then').value='';$('rule-notes').value='';await refresh({quiet:true});setMessage('Logic rule added. It will participate in the next cognitive cycle.','good');}catch(error){setMessage(`Rule creation failed: ${error.message}`,'bad');}finally{$('add-rule').disabled=false;}
  }

  $('refresh').onclick=()=>refresh();$('run-cycle').onclick=runCycle;$('submit-feedback').onclick=submitFeedback;$('add-rule').onclick=addRule;$('memory-search').oninput=renderMemories;
  refresh();
})();
