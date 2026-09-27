(() => {
  const $=id=>document.getElementById(id);
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let state={sources:[],observations:[],observationInventory:null,trainingObservations:[],trainingInventory:null,identityPeople:[],summary:{},systems:[],systemSummary:{}};
  async function req(url,opts={}){
    const r=await fetch(url,{cache:'no-store',...opts});let p={};try{p=await r.json()}catch(_){}
    if(!r.ok)throw new Error(p.detail||p.error||('HTTP '+r.status));return p;
  }
  const post=(url,body)=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  function jsonOrText(raw){const text=String(raw||'').trim();if(!text)return '';try{return JSON.parse(text)}catch(_){return text}}
  function candidatePresentation(x){
    const feature=String(x.feature_type||'');
    const value=x.value;
    if(feature==='artifact.document_text'){
      const text=String(value?.text||'');
      const preview=text.length>1400?text.slice(0,1400)+'…':text;
      return {
        badge:'DOCUMENT CONTENT · MEMORY ELIGIBLE AFTER APPROVAL',
        tone:'good',
        approve:'Approve document knowledge',
        preview:preview||JSON.stringify(value||{}),
      };
    }
    if(feature==='artifact.content_structure'){
      const structure=value?.structure||{};
      const keys=(structure.top_level_keys||[]).slice(0,20).join(', ');
      const signals=(value?.system_signals||[]).slice(0,20).join(', ');
      return {
        badge:'STRUCTURE ONLY · STAYS OUT OF LONG-TERM MEMORY',
        tone:'warn',
        approve:'Approve structure metadata',
        preview:[
          value?.relative_path||'',
          value?.parser?'parser '+value.parser:'',
          keys?'keys '+keys:'',
          signals?'signals '+signals:'',
        ].filter(Boolean).join(' · ')||JSON.stringify(value||{}),
      };
    }
    if(feature==='system.definition_candidate'){
      return {
        badge:'SYSTEM DEFINITION · CONFIRMS REGISTRY, NOT MEMORY',
        tone:'warn',
        approve:'Confirm system definition',
        preview:[
          value?.relative_path||'',
          (value?.system_signals||[]).length?'signals '+value.system_signals.join(', '):'',
        ].filter(Boolean).join(' · ')||JSON.stringify(value||{}),
      };
    }
    const raw=typeof value==='string'?value:JSON.stringify(value);
    return {
      badge:'LEARNING CONTENT · MEMORY ELIGIBLE AFTER APPROVAL',
      tone:'good',
      approve:'Approve learning',
      preview:raw.length>1400?raw.slice(0,1400)+'…':raw,
    };
  }
  function render(){
    const s=state.summary||{};
    $('m-sources').textContent=s.sources??0;$('m-observations').textContent=s.observations??0;$('m-pending').textContent=s.pending??0;$('m-approved').textContent=s.approved??0;$('m-training').textContent=s.training_pending??0;$('m-systems').textContent=state.systemSummary.confirmed??0;$('m-reviews').textContent=s.reviews??0;
    $('sources').innerHTML=state.sources.length?state.sources.map(x=>`<div class="source"><strong>${esc(x.metadata?.relative_path||x.source_ref)}</strong><span>${esc(x.modality)} · ${esc(x.person_id||'unassigned')} · ${esc(x.status||'registered')}</span><small>${esc(x.source_kind)} · ${esc(x.authorization_scope)} · ${esc(x.metadata?.media_type||'')}</small><small class="mono">${esc(x.source_id)}</small></div>`).join(''):'<div class="notice">No learning sources yet. Ingest an asset through MSC to register its provenance here.</div>';
    const activeSources=state.sources.filter(x=>(x.status||'registered')==='registered');
    $('obs-source').innerHTML=activeSources.map(x=>`<option value="${esc(x.source_id)}">${esc(x.metadata?.relative_path||x.source_ref)} · ${esc(x.modality)}</option>`).join('');
    $('add-observation').disabled=!activeSources.length;
    const renderObservation=(x,{trainingOnly=false}={})=>{
      const presentation=candidatePresentation(x);
      const learningActions=!trainingOnly && x.review_state==='pending'
        ? '<div class="actions"><button class="btn primary" data-review="approved" data-id="'+esc(x.observation_id)+'">'+esc(presentation.approve)+'</button><button class="btn" data-review="rejected" data-id="'+esc(x.observation_id)+'">Reject learning</button><button class="btn" data-review="outdated" data-id="'+esc(x.observation_id)+'">Outdated</button></div>'
        : '';
      const training=x.training_status
        ? '<small>training candidate · '+esc(x.training_status)+' · curation only, no training execution</small>'
        : '';
      const trainingActions=trainingOnly && x.review_state==='approved' && x.training_status==='pending'
        ? '<div class="actions"><button class="btn primary" data-training-review="approved" data-id="'+esc(x.observation_id)+'">Approve for training dataset</button><button class="btn" data-training-review="rejected" data-id="'+esc(x.observation_id)+'">Reject for training</button></div>'
        : '';
      const source=(state.sources||[]).find(item=>item.source_id===x.source_id);
      const sourceLabel=source?.source_name||source?.source_ref||'ingest source';
      return `<div class="observation ${esc(x.review_state)}"><strong>${esc(String(x.feature_type||'learning candidate').replaceAll('.',' · ').replaceAll('_',' '))}</strong><small class="${esc(presentation.tone)}">${esc(presentation.badge)}</small><span>${esc(presentation.preview)}</span><small>${esc(String(x.derivation_type||'derived').replaceAll('_',' '))} · confidence ${esc(x.confidence)} · ${esc(String(x.review_state||'').replaceAll('_',' '))}</small>${training}<small>source · ${esc(sourceLabel)}</small>${learningActions}${trainingActions}</div>`;
    };
    $('observations').innerHTML=state.observations.length
      ? state.observations.map(x=>renderObservation(x)).join('')
      : '<div class="notice">No pending Learning candidates. Sources may exist without semantic claims; that is intentional.</div>';
    $('training-observations').innerHTML=state.trainingObservations.length
      ? state.trainingObservations.map(x=>renderObservation(x,{trainingOnly:true})).join('')
      : '<div class="notice">No approved observations are waiting for training curation.</div>';
    document.querySelectorAll('[data-review]').forEach(b=>b.onclick=()=>review(b.dataset.id,b.dataset.review));
    document.querySelectorAll('[data-training-review]').forEach(b=>b.onclick=()=>reviewTraining(b.dataset.id,b.dataset.trainingReview));

    const inventory=state.observationInventory;
    if($('review-window')) $('review-window').textContent=inventory
      ? 'Showing '+state.observations.length+' of '+inventory.total+' pending candidate(s).'
      : 'Pending candidate inventory unavailable.';
    if($('learning-more')){
      $('learning-more').hidden=!inventory || inventory.next_offset===null || inventory.next_offset===undefined;
      $('learning-more').textContent=$('learning-more').hidden
        ? 'All pending candidates shown'
        : 'Load more · showing '+state.observations.length+' of '+inventory.total;
    }

    const trainingInventory=state.trainingInventory;
    if($('training-window')) $('training-window').textContent=trainingInventory
      ? 'Showing '+state.trainingObservations.length+' of '+trainingInventory.total+' approved observation(s) awaiting training review.'
      : 'Training candidate inventory unavailable.';
    if($('training-more')){
      $('training-more').hidden=!trainingInventory || trainingInventory.next_offset===null || trainingInventory.next_offset===undefined;
      $('training-more').textContent=$('training-more').hidden
        ? 'All training candidates shown'
        : 'Load more · showing '+state.trainingObservations.length+' of '+trainingInventory.total;
    }
    $('systems').innerHTML=state.systems.length?state.systems.map(x=>{
      const d=x.definition||{},p=x.provenance||{};
      const deps=Array.isArray(d.dependencies)?d.dependencies:[];
      return `<div class="source"><strong>${esc(x.title)} · ${esc(x.system_kind)}</strong><span>${esc(x.status)} · ${esc(x.source_project||'unscoped project')}</span><small>${esc(x.relative_path)} · SHA ${esc(String(x.source_sha256||'').slice(0,12))}…</small><small>parser ${esc(d.parser||'—')} · signals ${esc((d.system_signals||[]).join(', ')||'—')} · dependencies ${esc(deps.slice(0,8).join(', ')||'—')}</small><small class="mono">${esc(x.system_id)} · learning ${esc(p.learning_observation_id||x.learning_observation_id||'—')}</small></div>`;
    }).join(''):'<div class="notice">No engine/system definitions have been discovered yet.</div>';
  }
  async function refresh(){
    $('status').textContent='Refreshing Learning Fabric…';
    try{
      const [x,pending,training,systems,identity]=await Promise.all([
        req('/api/learning/state?limit=500'),
        req('/api/learning/observations?review_state=pending&limit=100&offset=0'),
        req('/api/learning/observations?review_state=approved&training_status=pending&limit=100&offset=0'),
        req('/api/systems/state?limit=500').catch(()=>({systems:[],summary:{}})),
        req('/api/identity/state').catch(()=>({people:[]}))
      ]);
      state.sources=x.sources||[];
      state.observations=pending.observations||[];
      state.observationInventory=pending;
      state.trainingObservations=training.observations||[];
      state.trainingInventory=training;
      state.identityPeople=identity.people||[];
      state.summary=x.summary||{};
      const contextSelect=$('context-person');
      if(contextSelect){
        const current=contextSelect.value;
        contextSelect.innerHTML='<option value="">All approved context</option>'
          +state.identityPeople.map(person=>
            '<option value="'+esc(person.person_id)+'">'
            +esc(person.display_name||person.person_id)
            +'</option>'
          ).join('');
        if(current&&state.identityPeople.some(person=>person.person_id===current)){
          contextSelect.value=current;
        }
      }
      state.systems=systems.systems||[];state.systemSummary=systems.summary||{};
      render();$('mode').textContent='LIVE · REVIEW GATED';$('status').textContent='Learning Fabric live · loaded '+state.observations.length+' of '+(state.summary.observations??state.observations.length)+' observations. Document/content candidates may materialize Memory after approval; structural candidates stay out of long-term Memory.';
    }catch(e){$('mode').textContent='ERROR';$('status').textContent='Learning Fabric unavailable: '+e.message}
  }
  async function syncIngest(){
    $('status').textContent='Syncing existing ingest provenance into Learning Fabric…';
    try{
      const x=await post('/api/learning/sync-ingest',{limit:0});
      $('status').textContent=`Sync complete · ${x.jobs_inspected||0} jobs inspected · ${x.sources_registered||0} artifact source registrations · ${(x.errors||[]).length} errors.`;
      await refresh();
    }catch(e){$('status').textContent='Ingest provenance sync failed: '+e.message}
  }
  async function loadMoreLearning(){
    const inventory=state.observationInventory;
    if(!inventory || inventory.next_offset===null || inventory.next_offset===undefined)return;
    try{
      const page=await req(
        '/api/learning/observations?review_state=pending&limit=100&offset='
        +encodeURIComponent(inventory.next_offset)
      );
      state.observations=[...state.observations,...(page.observations||[])];
      state.observationInventory={...page,offset:0};
      render();
    }catch(e){$('status').textContent='Could not load more pending Learning candidates: '+e.message}
  }

  async function loadMoreTraining(){
    const inventory=state.trainingInventory;
    if(!inventory || inventory.next_offset===null || inventory.next_offset===undefined)return;
    try{
      const page=await req(
        '/api/learning/observations?review_state=approved&training_status=pending&limit=100&offset='
        +encodeURIComponent(inventory.next_offset)
      );
      state.trainingObservations=[...state.trainingObservations,...(page.observations||[])];
      state.trainingInventory={...page,offset:0};
      render();
    }catch(e){$('status').textContent='Could not load more training candidates: '+e.message}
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
      await post('/api/learning/observations/'+encodeURIComponent(id)+'/review',{
        action,
        reviewer:'owner-admin',
        note:'Owner decision from Learning review queue'
      });
      $('status').textContent='Learning candidate '+action+'.';
      await refresh();
    }catch(e){$('status').textContent='Review failed: '+e.message}
  }
  async function reviewTraining(id,action){
    try{
      await post('/api/learning/observations/'+encodeURIComponent(id)+'/training-review',{
        action,
        reviewer:'owner-admin',
        note:'Owner decision from training curation queue'
      });
      $('status').textContent='Training candidate '+action+'. No model training was executed.';
      await refresh();
    }catch(e){$('status').textContent='Training candidate review failed: '+e.message}
  }
  async function loadContext(){
    const person=$('context-person').value.trim();
    try{
      const q=person?'?person_id='+encodeURIComponent(person)+'&limit=100':'?limit=100';
      const x=await req('/api/learning/context'+q);
      $('context').innerHTML=(x.items||[]).length?(x.items||[]).map(item=>`<div class="observation approved"><strong>${esc(item.feature_type)}</strong><span>${esc(typeof item.value==='string'?item.value:JSON.stringify(item.value))}</span><small>${esc(item.person_id||'unscoped')} · source ${esc(item.source_ref)} · ${esc(item.extractor)}</small></div>`).join(''):'<div class="notice">No approved context matches this scope.</div>';
    }catch(e){$('context').innerHTML='<div class="notice">'+esc(e.message)+'</div>'}
  }
  $('refresh').onclick=refresh;$('sync-ingest').onclick=syncIngest;$('add-observation').onclick=addObservation;$('load-context').onclick=loadContext;$('learning-more').onclick=loadMoreLearning;$('training-more').onclick=loadMoreTraining;refresh();
})();