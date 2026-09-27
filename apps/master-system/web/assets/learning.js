(() => {
  const $=id=>document.getElementById(id);
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let state={sources:[],observations:[],observationInventory:null,trainingObservations:[],trainingInventory:null,identityPeople:[],summary:{},systems:[],systemSummary:{}};

  async function req(url,opts={}){
    const r=await fetch(url,{cache:'no-store',...opts});
    let p={};try{p=await r.json()}catch(_){}
    if(!r.ok)throw new Error(p.detail||p.error||('HTTP '+r.status));
    return p;
  }
  const post=(url,body)=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});

  function words(value){
    return String(value||'').replaceAll('.',' ').replaceAll('_',' ').replace(/\s+/g,' ').trim();
  }
  function humanFeature(feature){
    const labels={
      'artifact.document_text':'Document knowledge',
      'artifact.content_structure':'Document structure',
      'system.definition_candidate':'System definition',
      'procedure.note':'Procedure',
      'relationship.note':'Relationship context',
      'event.note':'Event / outcome',
      'learning.note':'Learning note'
    };
    return labels[feature]||words(feature||'Learning candidate');
  }
  function humanValue(value,depth=0){
    if(value===null||value===undefined)return '';
    if(typeof value==='string')return value;
    if(typeof value==='number'||typeof value==='boolean')return String(value);
    if(depth>2)return '';
    if(Array.isArray(value)){
      return value.slice(0,10).map(x=>humanValue(x,depth+1)).filter(Boolean).join(' · ');
    }
    if(typeof value==='object'){
      if(typeof value.text==='string')return value.text;
      return Object.entries(value).slice(0,10).map(([k,v])=>{
        const rendered=humanValue(v,depth+1);
        return rendered?words(k)+': '+rendered:'';
      }).filter(Boolean).join(' · ');
    }
    return String(value);
  }
  function candidatePresentation(x){
    const feature=String(x.feature_type||'');
    const value=x.value;
    if(feature==='artifact.document_text'){
      return {badge:'Extracted source content',tone:'good',approve:'Approve meaning',preview:humanValue(value)};
    }
    if(feature==='artifact.content_structure'){
      const structure=value?.structure||{};
      const details=[
        value?.relative_path||'',
        value?.parser?'parser '+value.parser:'',
        (structure.top_level_keys||[]).slice(0,8).join(', ')
      ].filter(Boolean).join(' · ');
      return {badge:'Structure only',tone:'warn',approve:'Accept structure',preview:details};
    }
    if(feature==='system.definition_candidate'){
      return {badge:'Detected system definition',tone:'warn',approve:'Confirm system',preview:[
        value?.relative_path||'',
        (value?.system_signals||[]).slice(0,10).join(', ')
      ].filter(Boolean).join(' · ')};
    }
    return {badge:'Learning candidate',tone:'good',approve:'Approve',preview:humanValue(value)};
  }
  function clipped(text,limit=900){
    text=String(text||'').trim();
    return text.length>limit?text.slice(0,limit).trimEnd()+'…':text;
  }
  function sourceLabel(source){
    return source?.metadata?.relative_path||source?.source_ref||'ingest source';
  }
  function renderObservation(x,{trainingOnly=false}={}){
    const p=candidatePresentation(x);
    const source=state.sources.find(item=>item.source_id===x.source_id);
    const learningActions=!trainingOnly&&x.review_state==='pending'
      ? '<div class="actions"><button class="btn primary" data-review="approved" data-id="'+esc(x.observation_id)+'">'+esc(p.approve)+'</button><button class="btn" data-review="rejected" data-id="'+esc(x.observation_id)+'">Reject</button><button class="btn" data-review="outdated" data-id="'+esc(x.observation_id)+'">Outdated</button></div>'
      : '';
    const trainingActions=trainingOnly&&x.review_state==='approved'&&x.training_status==='pending'
      ? '<div class="actions"><button class="btn primary" data-training-review="approved" data-id="'+esc(x.observation_id)+'">Use in training dataset</button><button class="btn" data-training-review="rejected" data-id="'+esc(x.observation_id)+'">Keep out</button></div>'
      : '';
    return '<article class="review-card '+esc(x.review_state||'')+'">'
      +'<strong>'+esc(humanFeature(x.feature_type))+'</strong>'
      +'<small class="'+esc(p.tone)+'">'+esc(p.badge)+'</small>'
      +'<span>'+esc(clipped(p.preview))+'</span>'
      +'<small>'+esc(words(x.derivation_type||'derived'))+' · confidence '+Math.round(Number(x.confidence||0)*100)+'% · source '+esc(sourceLabel(source))+'</small>'
      +learningActions+trainingActions+'</article>';
  }

  function render(){
    const s=state.summary||{};
    $('m-sources').textContent=s.sources??0;
    $('m-pending').textContent=s.pending??state.observationInventory?.total??0;
    $('m-approved').textContent=s.approved??0;
    $('m-training').textContent=s.training_pending??state.trainingInventory?.total??0;
    $('training-summary').textContent=(state.trainingInventory?.total||0)?'· '+state.trainingInventory.total+' waiting':'';

    $('observations').innerHTML=state.observations.length
      ? state.observations.map(x=>renderObservation(x)).join('')
      : '<div class="notice good">Nothing needs Learning review right now.</div>';
    $('training-observations').innerHTML=state.trainingObservations.length
      ? state.trainingObservations.map(x=>renderObservation(x,{trainingOnly:true})).join('')
      : '<div class="notice">No approved items are waiting for training curation.</div>';

    const inv=state.observationInventory;
    $('review-window').textContent=inv
      ? 'Showing '+state.observations.length+' of '+inv.total
      : 'Review inventory unavailable';
    $('learning-more').hidden=!inv||inv.next_offset===null||inv.next_offset===undefined;
    if(!$('learning-more').hidden)$('learning-more').textContent='Load more · '+state.observations.length+' of '+inv.total;

    const tinv=state.trainingInventory;
    $('training-window').textContent=tinv?'Showing '+state.trainingObservations.length+' of '+tinv.total:'';
    $('training-more').hidden=!tinv||tinv.next_offset===null||tinv.next_offset===undefined;

    $('sources').innerHTML=state.sources.slice(0,12).map(x=>
      '<div class="compact-item"><strong>'+esc(sourceLabel(x))+'</strong><span>'+esc(words(x.modality))+' · '+esc(x.status||'registered')+'</span><small>'+esc(x.person_id||'unassigned')+'</small></div>'
    ).join('')||'<div class="notice">No Learning sources yet.</div>';

    $('systems').innerHTML=state.systems.slice(0,25).map(x=>{
      const review=x.status==='pending_owner_review'
        ? '<div class="actions"><button class="btn primary" data-system-review="approve" data-system-id="'+esc(x.system_id)+'">Confirm</button><button class="btn" data-system-review="reject" data-system-id="'+esc(x.system_id)+'">Reject</button></div>'
        : '';
      const activation=x.status==='confirmed'
        ? '<div class="actions"><button class="btn '+(x.activation_status==='active'?'':'primary')+'" data-system-activate="'+(x.activation_status==='active'?'off':'on')+'" data-system-id="'+esc(x.system_id)+'">'+(x.activation_status==='active'?'Deactivate':'Activate')+'</button><button class="btn" data-system-detail="'+esc(x.system_id)+'">View definition</button></div>'
        : '<div class="actions"><button class="btn" data-system-detail="'+esc(x.system_id)+'">View definition</button></div>';
      const runtime={
        running:'running · ingest adapter verified',
        active_definition:'active in MSC fabrics',
        active_definition_no_endpoint:'active definition · no executable endpoint',
        endpoint_ready:'endpoint discovered · runtime verification pending',
        ingest_adapter_unconfigured:'ingest adapter registered but not configured',
        ingest_registration_failed:'ingest activation failed',
        runtime_verification_unavailable:'runtime verification unavailable'
      }[x.runtime_status]||(x.activation_status==='active'?'active definition':'inactive');
      return '<div class="compact-item"><strong>'+esc(x.title||'Detected system')+'</strong><span>'+esc(words(x.system_kind))+' · '+esc(x.status||'candidate')+' · '+esc(runtime)+'</span><small>'+esc(x.relative_path||'')+'</small>'+review+activation+'<div class="notice" data-system-detail-box="'+esc(x.system_id)+'" hidden></div></div>';
    }).join('')||'<div class="notice">No detected systems.</div>';

    const activeSources=state.sources.filter(x=>(x.status||'registered')==='registered');
    $('obs-source').innerHTML=activeSources.slice(0,100).map(x=>
      '<option value="'+esc(x.source_id)+'">'+esc(sourceLabel(x))+'</option>'
    ).join('');
    $('add-observation').disabled=!activeSources.length;

    document.querySelectorAll('[data-review]').forEach(b=>b.onclick=()=>review(b.dataset.id,b.dataset.review));
    document.querySelectorAll('[data-training-review]').forEach(b=>b.onclick=()=>reviewTraining(b.dataset.id,b.dataset.trainingReview));
    document.querySelectorAll('[data-system-review]').forEach(b=>b.onclick=()=>reviewSystem(b.dataset.systemId,b.dataset.systemReview));
    document.querySelectorAll('[data-system-activate]').forEach(b=>b.onclick=()=>activateSystem(b.dataset.systemId,b.dataset.systemActivate==='on'));
    document.querySelectorAll('[data-system-detail]').forEach(b=>b.onclick=()=>showSystemDetail(b.dataset.systemDetail));
  }

  async function refresh(){
    $('status').textContent='Refreshing Learning…';
    try{
      const [x,pending,training,systems,identity]=await Promise.all([
        req('/api/learning/state?limit=100'),
        req('/api/learning/observations?review_state=pending&limit=25&offset=0'),
        req('/api/learning/observations?review_state=approved&training_status=pending&limit=20&offset=0'),
        req('/api/systems/state?limit=50').catch(()=>({systems:[],summary:{}})),
        req('/api/identity/state').catch(()=>({people:[]}))
      ]);
      state.sources=x.sources||[];
      state.observations=pending.observations||[];
      state.observationInventory=pending;
      state.trainingObservations=training.observations||[];
      state.trainingInventory=training;
      state.identityPeople=identity.people||[];
      state.summary=x.summary||{};
      state.systems=systems.systems||[];
      state.systemSummary=systems.summary||{};
      const select=$('context-person'),current=select.value;
      select.innerHTML='<option value="">All approved context</option>'+state.identityPeople.map(p=>'<option value="'+esc(p.person_id)+'">'+esc(p.display_name||p.person_id)+'</option>').join('');
      if(current&&state.identityPeople.some(p=>p.person_id===current))select.value=current;
      render();
      $('mode').textContent='LIVE · REVIEW';
      $('status').textContent='Learning ready · '+(pending.total||0)+' item(s) need owner review.';
    }catch(e){
      $('mode').textContent='ERROR';
      $('status').textContent='Learning unavailable: '+e.message;
    }
  }

  async function reviewSystem(id,action){
    try{
      await post('/api/systems/'+encodeURIComponent(id)+'/review',{
        action,
        reviewer:'owner-admin',
        note:'Owner decision from detected systems review'
      });
      $('status').textContent='System '+(action==='approve'?'confirmed':'rejected')+'.';
      await refresh();
    }catch(e){$('status').textContent='System review failed: '+e.message}
  }
  async function activateSystem(id,active){
    try{
      const result=await post('/api/systems/'+encodeURIComponent(id)+'/activation',{
        active,
        targets:active?['ingest','cognitive_fabrics']:[],
        actor:'owner-admin',
        note:active?'Owner activated detected system':'Owner deactivated detected system'
      });
      const ingest=(result.integrations||[]).find(x=>x.target==='ingest');
      $('status').textContent=active
        ? 'System activated · '+(ingest?.status||'registered with MSC')+'.'
        : 'System deactivated.';
      await refresh();
    }catch(e){$('status').textContent='System activation failed: '+e.message}
  }
  async function showSystemDetail(id){
    const box=document.querySelector('[data-system-detail-box="'+CSS.escape(id)+'"]');
    if(!box)return;
    try{
      const result=await req('/api/systems/'+encodeURIComponent(id));
      const x=result.system||{};
      const def=x.definition||{};
      const values=def.safe_scalar_values||{};
      box.hidden=false;
      box.innerHTML='<strong>Definition</strong><span>Runtime: '+esc(x.runtime_status||'inactive')+' · targets: '+esc((x.activation_targets||[]).join(', ')||'none')+'</span><span>Signals: '+esc((def.system_signals||[]).join(', ')||'—')+'</span><span>Dependencies: '+esc((def.dependencies||[]).join(', ')||'—')+'</span><span>Endpoint: '+esc(x.executable_endpoint||'none discovered')+'</span><small>'+esc(Object.entries(values).slice(0,12).map(([k,v])=>words(k)+': '+String(v)).join(' · '))+'</small>';
    }catch(e){box.hidden=false;box.textContent='Could not load definition: '+e.message}
  }

  async function syncIngest(){
    $('status').textContent='Repairing ingest → Learning projection…';
    try{
      const x=await post('/api/learning/sync-ingest',{limit:0,refresh_analysis:true});
      const re=x.reanalysis||{};
      $('status').textContent='Repair complete · '+(re.attempted||0)+' artifacts reanalyzed · '+(x.jobs_inspected||0)+' jobs reprojected · '+(x.sources_registered||0)+' Learning sources · '+((x.errors||[]).length)+' errors.';
      await refresh();
    }catch(e){$('status').textContent='Sync failed: '+e.message}
  }
  async function loadMoreLearning(){
    const inv=state.observationInventory;
    if(!inv||inv.next_offset===null||inv.next_offset===undefined)return;
    try{
      const page=await req('/api/learning/observations?review_state=pending&limit=25&offset='+encodeURIComponent(inv.next_offset));
      state.observations=[...state.observations,...(page.observations||[])];
      state.observationInventory={...page,offset:0};
      render();
    }catch(e){$('status').textContent='Could not load more: '+e.message}
  }
  async function loadMoreTraining(){
    const inv=state.trainingInventory;
    if(!inv||inv.next_offset===null||inv.next_offset===undefined)return;
    try{
      const page=await req('/api/learning/observations?review_state=approved&training_status=pending&limit=20&offset='+encodeURIComponent(inv.next_offset));
      state.trainingObservations=[...state.trainingObservations,...(page.observations||[])];
      state.trainingInventory={...page,offset:0};
      render();
    }catch(e){$('status').textContent='Could not load more training items: '+e.message}
  }
  async function addObservation(){
    const value=$('obs-value').value.trim();
    if(!value){$('status').textContent='Write the Learning note first.';return}
    try{
      await post('/api/learning/observations',{
        source_id:$('obs-source').value,
        feature_type:$('obs-feature').value,
        value,
        confidence:Number($('obs-confidence').value||0.8),
        derivation_type:'documented',
        extractor:'owner-ui',
        review_state:'pending'
      });
      $('obs-value').value='';
      await refresh();
    }catch(e){$('status').textContent='Could not add note: '+e.message}
  }
  async function review(id,action){
    try{
      await post('/api/learning/observations/'+encodeURIComponent(id)+'/review',{action,reviewer:'owner-admin',note:'Owner decision from Learning review'});
      await refresh();
    }catch(e){$('status').textContent='Review failed: '+e.message}
  }
  async function reviewTraining(id,action){
    try{
      await post('/api/learning/observations/'+encodeURIComponent(id)+'/training-review',{action,reviewer:'owner-admin',note:'Owner training curation decision'});
      await refresh();
    }catch(e){$('status').textContent='Training review failed: '+e.message}
  }
  async function loadContext(){
    const person=$('context-person').value.trim();
    try{
      const q=person?'?person_id='+encodeURIComponent(person)+'&limit=30':'?limit=30';
      const x=await req('/api/learning/context'+q);
      $('context').innerHTML=(x.items||[]).map(item=>
        '<div class="compact-item"><strong>'+esc(humanFeature(item.feature_type))+'</strong><span>'+esc(clipped(humanValue(item.value),700))+'</span><small>'+esc(item.person_id||'unscoped')+' · '+esc(item.source_ref||'source')+'</small></div>'
      ).join('')||'<div class="notice">No approved context matches this scope.</div>';
    }catch(e){$('context').innerHTML='<div class="notice">'+esc(e.message)+'</div>'}
  }

  $('refresh').onclick=refresh;
  $('sync-ingest').onclick=syncIngest;
  $('add-observation').onclick=addObservation;
  $('load-context').onclick=loadContext;
  $('learning-more').onclick=loadMoreLearning;
  $('training-more').onclick=loadMoreTraining;
  refresh();
})();
