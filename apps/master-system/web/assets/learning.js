(() => {
  const $=id=>document.getElementById(id);
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let state={sources:[],observations:[],summary:{}};
  async function req(url,opts={}){
    const r=await fetch(url,{cache:'no-store',...opts});let p={};try{p=await r.json()}catch(_){}
    if(!r.ok)throw new Error(p.detail||p.error||('HTTP '+r.status));return p;
  }
  const post=(url,body)=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  function jsonOrText(raw){const text=String(raw||'').trim();if(!text)return '';try{return JSON.parse(text)}catch(_){return text}}
  function render(){
    const s=state.summary||{};
    const activeSources=state.sources.filter(x=>String(x.status||'registered')==='registered');
    $('m-sources').textContent=s.sources_registered!==undefined?`${s.sources_registered}/${s.sources??s.sources_registered}`:(s.sources??0);$('m-observations').textContent=s.observations??0;$('m-pending').textContent=s.pending_active!==undefined?`${s.pending_active}/${s.pending??s.pending_active}`:(s.pending??0);$('m-approved').textContent=s.approved_active!==undefined?`${s.approved_active}/${s.approved??s.approved_active}`:(s.approved??0);$('m-reviews').textContent=s.reviews??0;
    $('sources').innerHTML=state.sources.length?state.sources.map(x=>`<div class="source"><strong>${esc(x.metadata?.relative_path||x.source_ref)}</strong><span>${esc(x.modality)} · ${esc(x.person_id||'unassigned')} · source ${esc(x.status||'registered')} · extraction ${esc(x.metadata?.extraction_status||'unknown')}</span><small>${esc(x.source_kind)} · ${esc(x.authorization_scope)} · ${esc(x.metadata?.media_type||'')}</small><small class="mono">${esc(x.source_id)}</small></div>`).join(''):'<div class="notice">No learning sources yet. Ingest an asset through MSC to register its provenance here.</div>';
    $('obs-source').innerHTML=activeSources.map(x=>`<option value="${esc(x.source_id)}">${esc(x.metadata?.relative_path||x.source_ref)} · ${esc(x.modality)}</option>`).join('');
    $('add-observation').disabled=!activeSources.length;
    $('observations').innerHTML=state.observations.length?state.observations.map(x=>`<div class="observation ${esc(x.review_state)}"><strong>${esc(x.feature_type)}</strong><span>${esc(typeof x.value==='string'?x.value:JSON.stringify(x.value))}</span><small>${esc(x.derivation_type)} · ${esc(x.extractor)} · confidence ${esc(x.confidence)} · ${esc(x.review_state)}</small><small class="mono">${esc(x.source_id)}</small>${x.review_state==='pending'?'<div class="actions"><button class="btn primary" data-review="approved" data-id="'+esc(x.observation_id)+'">Approve</button><button class="btn" data-review="rejected" data-id="'+esc(x.observation_id)+'">Reject</button><button class="btn" data-review="outdated" data-id="'+esc(x.observation_id)+'">Outdated</button></div>':''}</div>`).join(''):'<div class="notice">No candidate observations yet. Sources may exist without semantic claims; that is intentional.</div>';
    document.querySelectorAll('[data-review]').forEach(b=>b.onclick=()=>review(b.dataset.id,b.dataset.review));
  }
  async function refresh(){
    $('status').textContent='Refreshing Learning Fabric…';
    try{
      const x=await req('/api/learning/state?limit=200');state.sources=x.sources||[];state.observations=x.observations||[];state.summary=x.summary||{};render();$('mode').textContent='LIVE · REVIEW GATED';const retired=Number(state.summary?.sources_superseded||0);$('status').textContent='Learning Fabric live. Only approved observations from active sources enter retrieval context.'+(retired?` ${retired} superseded source(s) retained for provenance history.`:'');
    }catch(e){$('mode').textContent='ERROR';$('status').textContent='Learning Fabric unavailable: '+e.message}
  }
  async function syncIngest(){
    $('status').textContent='Syncing existing ingest provenance into Learning Fabric…';
    try{
      const x=await post('/api/learning/sync-ingest',{limit:500});
      $('status').textContent=`Sync complete · ${x.jobs_inspected||0} jobs inspected · ${x.sources_registered||0} artifact source registrations · ${(x.errors||[]).length} errors.`;
      await refresh();
    }catch(e){$('status').textContent='Ingest provenance sync failed: '+e.message}
  }
  async function addObservation(){
    try{
      await post('/api/learning/observations',{
        source_id:$('obs-source').value,feature_type:$('obs-feature').value,
        value:jsonOrText($('obs-value').value),confidence:Number($('obs-confidence').value),
        derivation_type:$('obs-derivation').value,extractor:$('obs-extractor').value,
        review_state:'pending'
      });
      $('obs-feature').value='';$('obs-value').value='';await refresh();
    }catch(e){$('status').textContent='Candidate creation failed: '+e.message}
  }
  async function review(id,action){
    try{
      const note=window.prompt('Optional review note','')||'';
      await post('/api/learning/observations/'+encodeURIComponent(id)+'/review',{action,reviewer:'owner-admin',note});
      await refresh();
    }catch(e){$('status').textContent='Review failed: '+e.message}
  }
  async function loadContext(){
    const person=$('context-person').value.trim();
    try{
      const q=person?'?person_id='+encodeURIComponent(person)+'&limit=100':'?limit=100';
      const x=await req('/api/learning/context'+q);
      $('context').innerHTML=(x.items||[]).length?(x.items||[]).map(item=>`<div class="observation approved"><strong>${esc(item.feature_type)}</strong><span>${esc(typeof item.value==='string'?item.value:JSON.stringify(item.value))}</span><small>${esc(item.person_id||'unscoped')} · source ${esc(item.source_ref)} · ${esc(item.extractor)}</small></div>`).join(''):'<div class="notice">No approved context matches this scope.</div>';
    }catch(e){$('context').innerHTML='<div class="notice">'+esc(e.message)+'</div>'}
  }
  $('refresh').onclick=refresh;$('sync-ingest').onclick=syncIngest;$('add-observation').onclick=addObservation;$('load-context').onclick=loadContext;refresh();
})();