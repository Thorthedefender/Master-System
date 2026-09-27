(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const stamp = value => { if(!value)return '—'; const d=new Date(value); return Number.isNaN(d.getTime())?String(value):d.toLocaleString(); };
  async function req(url, options={}) { const response=await fetch(url,{cache:'no-store',...options}); let payload={}; try{payload=await response.json();}catch(_){} if(!response.ok)throw new Error(payload.detail||payload.error||`${response.status} ${response.statusText}`); return payload; }
  const post=(url,body={})=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  let model=null,currentPrediction=null;

  function parseValue(raw){const text=String(raw??'').trim();if(!text)return '';try{return JSON.parse(text);}catch(_){return text;}}
  function parseFacts(text){const out={};for(const raw of String(text||'').split(/\r?\n/)){const line=raw.trim();if(!line||line.startsWith('#'))continue;const i=line.indexOf('=');if(i<1)continue;const key=line.slice(0,i).trim();if(key)out[key]=parseValue(line.slice(i+1));}return out;}
  function setStatus(text,tone='good'){const el=$('status');el.textContent=text;el.className=`pill ${tone}`;}
  function setMessage(text,tone=''){const el=$('message');el.textContent=text;el.className=`notice ${tone}`.trim();}
  function metric(id,value,tone=''){const el=$(id);el.textContent=value;el.className=`value ${tone}`.trim();}

  function renderState(){
    const s=model?.summary||{};
    metric('m-entities',s.entities??0,(s.entities||0)?'ok':'');
    metric('m-relations',s.relations??0,(s.relations||0)?'ok':'');
    metric('m-open',s.open_predictions??0,(s.open_predictions||0)?'warn':'ok');
    metric('m-resolved',s.resolved_predictions??0);
    metric('m-error',`${Math.round(Number(s.average_prediction_error||0)*100)}%`,Number(s.average_prediction_error||0)>.45?'warn':'');
    renderEntities();renderRelations();renderPredictions();renderEvents();
  }

  function humanStateValue(value){
    if(value===null||value===undefined)return '';
    if(typeof value==='string'||typeof value==='number'||typeof value==='boolean')return String(value);
    if(Array.isArray(value))return value.slice(0,8).map(humanStateValue).filter(Boolean).join(', ');
    if(typeof value==='object')return Object.entries(value).slice(0,6).map(([k,v])=>String(k).replaceAll('_',' ')+' '+humanStateValue(v)).join(' · ');
    return String(value);
  }
  function stateHtml(state){
    const hidden=new Set(['extracted_text','artifact_id','job_id','sha256']);
    const entries=Object.entries(state||{}).filter(([k])=>!hidden.has(k));
    return `<div class="state-row">${entries.slice(0,10).map(([k,v])=>`<b>${esc(String(k).replaceAll('_',' '))}: ${esc(humanStateValue(v))}</b>`).join('')}</div>`;
  }
  function renderEntities(){
    const rows=model?.entities||[];
    $('entities').innerHTML=rows.length?rows.map(e=>{
      const source=e.kind==='source_artifact'&&e.state?.extracted_text
        ? '<span>'+esc(String(e.state.extracted_text).slice(0,500))+(String(e.state.extracted_text).length>500?'…':'')+'</span>'
        : '';
      const context=e.kind==='source_artifact'
        ? '<small>'+esc(e.state?.source_project||'ingest')+' · '+esc(e.state?.relative_path||e.name)+'</small>'
        : '';
      return `<article class="entity" data-entity="${esc(e.entity_id)}"><span class="entity-kind">${esc(String(e.kind||'entity').replaceAll('_',' '))}</span><strong>${esc(e.name)}</strong>${context}${source}${stateHtml(e.state)}<small>confidence ${Math.round(Number(e.confidence||0)*100)}% · ${esc(stamp(e.updated_at))}</small></article>`;
    }).join(''):'<div class="notice">No world entities yet.</div>';
    document.querySelectorAll('[data-entity]').forEach(el=>el.onclick=()=>{const id=el.dataset.entity;$('rel-source').value=id;$('sim-entity').value=id;setMessage(`Selected entity ${id.slice(0,12)} for relationship/simulation input.`,'good');});
  }
  function renderRelations(){
    const rows=model?.relations||[];
    $('relations').innerHTML=rows.length?rows.map(r=>`<div class="relation"><strong>${esc(r.predicate)}</strong><span>${esc(r.source_id.slice(0,12))} → ${esc(r.target_id.slice(0,12))} · confidence ${Math.round(Number(r.confidence||0)*100)}%</span></div>`).join(''):'<div class="notice">No explicit relationships yet.</div>';
  }
  function renderPredictions(){
    const rows=model?.predictions||[];
    $('predictions').innerHTML=rows.length?rows.map(p=>`<div class="prediction" data-prediction="${esc(p.prediction_id)}"><strong>${esc(p.subject)}</strong><span>${esc(JSON.stringify(p.expected))}</span><small>${esc(p.status.toUpperCase())} · confidence ${Math.round(Number(p.confidence||0)*100)}%${p.error_score!=null?` · error ${Math.round(Number(p.error_score)*100)}%`:''} · ${esc(stamp(p.created_at))}</small></div>`).join(''):'<div class="notice">No predictions yet.</div>';
    document.querySelectorAll('[data-prediction]').forEach(el=>el.onclick=()=>openPrediction(el.dataset.prediction));
  }
  function renderEvents(){
    const rows=model?.events||[];
    $('events').innerHTML=rows.length?rows.slice(0,30).map(e=>`<div class="event"><strong>${esc(e.event_type)}</strong><span>${esc(e.payload?.subject||e.payload?.kind||e.payload?.predicate||e.subject_ref||'world event')}</span><small>${esc(stamp(e.created_at))}</small></div>`).join(''):'<div class="notice">No world-model events yet.</div>';
  }

  async function refresh({quiet=false}={}){
    try{if(!quiet)setMessage('Refreshing World Model…');model=await req('/api/world/state?limit=80');renderState();setStatus('ONLINE','good');if(!quiet)setMessage(`World Model online · ${model.summary.entities} entities · ${model.summary.open_predictions} open predictions.`,'good');}
    catch(error){setStatus('OFFLINE','bad');setMessage(`World Model unavailable: ${error.message}`,'bad');}
  }

  function openPrediction(id){
    currentPrediction=(model?.predictions||[]).find(p=>p.prediction_id===id)||null;if(!currentPrediction)return;
    $('drawer-title').textContent=currentPrediction.subject;$('drawer-label').textContent=currentPrediction.status==='open'?'OPEN PREDICTION':'RESOLVED PREDICTION';
    $('drawer-content').textContent=`Expected\n${JSON.stringify(currentPrediction.expected,null,2)}\n\nBasis\n${JSON.stringify(currentPrediction.basis,null,2)}\n\nConfidence: ${Math.round(currentPrediction.confidence*100)}%${currentPrediction.observed?`\n\nObserved\n${JSON.stringify(currentPrediction.observed,null,2)}\n\nPrediction error: ${Math.round(currentPrediction.error_score*100)}%`:''}`;
    $('resolve-box').style.display=currentPrediction.status==='open'?'block':'none';
    $('drawer-result').innerHTML=currentPrediction.status==='resolved'?`<div class="notice">Resolved ${esc(stamp(currentPrediction.resolved_at))} · error ${Math.round(Number(currentPrediction.error_score||0)*100)}%</div>`:'';
    $('drawer').classList.add('open');$('drawer-backdrop').classList.add('open');$('drawer').setAttribute('aria-hidden','false');
  }
  function closeDrawer(){$('drawer').classList.remove('open');$('drawer-backdrop').classList.remove('open');$('drawer').setAttribute('aria-hidden','true');currentPrediction=null;}

  $('refresh').onclick=()=>refresh();
  $('observe-submit').onclick=async()=>{
    const name=$('observe-name').value.trim(),state=parseFacts($('observe-state').value);if(!name||!Object.keys(state).length){$('observe-result').textContent='Name and at least one state field are required.';return;}
    try{const result=await post('/api/world/observe',{kind:$('observe-kind').value.trim()||'entity',name,state,confidence:Number($('observe-confidence').value||0.8),source_kind:'operator-world-ui',source_ref:$('observe-source').value.trim()||null});$('observe-result').textContent=`Observed ${result.entity.name} · ${result.entity.entity_id}`;$('observe-name').value='';$('observe-state').value='';await refresh({quiet:true});}catch(error){$('observe-result').textContent=`Observation failed: ${error.message}`;}
  };
  $('rel-submit').onclick=async()=>{
    try{await post('/api/world/relate',{source_id:$('rel-source').value.trim(),predicate:$('rel-predicate').value.trim()||'related_to',target_id:$('rel-target').value.trim(),confidence:0.85});setMessage('World relationship recorded.','good');await refresh({quiet:true});}catch(error){setMessage(`Relationship failed: ${error.message}`,'bad');}
  };
  $('predict-submit').onclick=async()=>{
    const subject=$('predict-subject').value.trim(),expected=parseFacts($('predict-expected').value);if(!subject||!Object.keys(expected).length){$('predict-result').textContent='Subject and at least one expected field are required.';return;}
    try{const result=await post('/api/world/predict',{subject,expected,basis:$('predict-basis').value.split(',').map(x=>x.trim()).filter(Boolean),confidence:Number($('predict-confidence').value||0.6)});$('predict-result').textContent=`Prediction ${result.prediction.prediction_id.slice(0,12)} recorded and awaiting outcome.`;$('predict-subject').value='';$('predict-expected').value='';await refresh({quiet:true});}catch(error){$('predict-result').textContent=`Prediction failed: ${error.message}`;}
  };
  $('simulate').onclick=async()=>{
    const entity_id=$('sim-entity').value.trim(),state=parseFacts($('sim-state').value);if(!entity_id||!Object.keys(state).length){$('simulation-result').innerHTML='<div class="notice">Entity ID and hypothetical state are required.</div>';return;}
    $('simulation-result').innerHTML='<div class="notice">Running counterfactual…</div>';
    try{const result=await post('/api/world/simulate',{changes:[{entity_id,state}],assumptions:$('sim-assumptions').value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)});const impacts=(result.derived_impacts||[]).map(x=>`<div class="impact"><strong>${esc(x.entity_id.slice(0,12))}</strong><span>${esc(x.predicate)} on ${esc(x.because.slice(0,12))} → ${esc(JSON.stringify(x.derived))}</span></div>`).join('');$('simulation-result').innerHTML=`<div class="simulation"><strong>Simulation ${esc(result.simulation_id.slice(0,12))}</strong><span>Authoritative mutation: NO · ${result.changes.length} direct change(s) · ${result.derived_impacts.length} derived impact(s)</span>${impacts||'<span>No dependency impacts were derived.</span>'}</div>`;}catch(error){$('simulation-result').innerHTML=`<div class="notice">Simulation failed: ${esc(error.message)}</div>`;}
  };
  $('resolve-submit').onclick=async()=>{
    if(!currentPrediction)return;const observed=parseFacts($('resolve-observed').value);if(!Object.keys(observed).length){$('drawer-result').innerHTML='<div class="notice">Observed state is required.</div>';return;}
    try{const result=await post('/api/world/resolve',{prediction_id:currentPrediction.prediction_id,observed,notes:$('resolve-notes').value.trim()});$('drawer-result').innerHTML=`<div class="notice">Resolved · prediction error ${Math.round(Number(result.prediction.error_score||0)*100)}% · accuracy ${Math.round(Number(result.accuracy||0)*100)}%${result.learned_memory_id?` · learned episode ${esc(result.learned_memory_id.slice(0,12))}`:''}</div>`;await refresh({quiet:true});}catch(error){$('drawer-result').innerHTML=`<div class="notice">Resolve failed: ${esc(error.message)}</div>`;}
  };
  $('drawer-close').onclick=closeDrawer;$('drawer-backdrop').onclick=closeDrawer;document.addEventListener('keydown',e=>{if(e.key==='Escape')closeDrawer();});
  refresh();
})();
