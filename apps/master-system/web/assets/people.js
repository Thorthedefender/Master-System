(() => {
  const $=id=>document.getElementById(id);
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let state={identity:{people:[],summary:{}},routing:{people:[],summary:{}},selected:null};

  async function req(url,opts={}){
    const r=await fetch(url,{cache:'no-store',...opts});
    let p={};try{p=await r.json()}catch(_){}
    if(!r.ok)throw new Error(p.detail||p.error||('HTTP '+r.status));
    return p;
  }
  function jsonOrText(raw){
    const t=String(raw||'').trim();
    if(!t)return '';
    try{return JSON.parse(t)}catch(_){return t}
  }
  function selectedPerson(){return state.identity.people.find(x=>x.person_id===state.selected)||null}
  function routingFor(personId){return (state.routing.people||[]).find(x=>x.person_ref===personId)||null}
  function renderMetrics(){
    const s=state.identity.summary||{},r=state.routing.summary||{};
    $('m-people').textContent=s.people??0;$('m-assertions').textContent=s.assertions??0;$('m-pending').textContent=s.pending_review??0;$('m-conflicts').textContent=s.conflicting_unresolved??0;$('m-routing').textContent=r.people_known??0;
  }
  function renderPeople(){
    const root=$('people-grid'),rows=state.identity.people||[];
    root.innerHTML=rows.length?rows.map(p=>`<button class="person-card${p.person_id===state.selected?' active':''}" data-person="${esc(p.person_id)}"><strong>${esc(p.display_name)}</strong><span>${esc(p.relationship_role)}</span><small>${p.assertion_count||0} assertions · ${p.pending_review||0} pending</small><small class="mono">${esc(p.person_id)}</small></button>`).join(''):'<div class="notice">No authoritative people yet. Create the first identity record here.</div>';
    root.querySelectorAll('[data-person]').forEach(b=>b.onclick=()=>selectPerson(b.dataset.person));
  }
  async function selectPerson(id){
    state.selected=id;renderPeople();$('add-assertion').disabled=!id;
    try{
      const d=await req('/api/identity/people/'+encodeURIComponent(id));
      const p=d.person||{};$('person-title').textContent=p.display_name||id;
      $('person-meta').innerHTML=`<b>${esc(p.relationship_role)}</b> · <span class="mono">${esc(p.person_id)}</span> · status ${esc(p.status)}</span>`;
      renderAssertions(d.assertions||[]);renderRouting(id);
    }catch(e){$('status').textContent='Identity load failed: '+e.message}
  }
  function valueText(v){return typeof v==='string'?v:JSON.stringify(v)}
  function renderAssertions(rows){
    const root=$('assertions');
    root.innerHTML=rows.length?rows.map(a=>`<div class="assertion ${esc(a.review_state)}"><strong>${esc(a.subject_key)}</strong><span>${esc(valueText(a.value))}</span><small>${esc(a.evidence_class)} · ${esc(a.review_state)} · confidence ${esc(a.confidence)} · source ${esc(a.source_actor)}</small><small>${a.source_ref?'ref '+esc(a.source_ref)+' · ':''}${a.supersedes_id?'supersedes '+esc(a.supersedes_id):''}</small>${a.review_state==='pending'?'<div class="actions"><button class="btn" data-review="confirmed" data-id="'+esc(a.assertion_id)+'">Confirm</button><button class="btn" data-review="partial" data-id="'+esc(a.assertion_id)+'">Partially true</button><button class="btn" data-review="corrected" data-id="'+esc(a.assertion_id)+'">Correct</button><button class="btn" data-review="outdated" data-id="'+esc(a.assertion_id)+'">Outdated</button><button class="btn" data-review="rejected" data-id="'+esc(a.assertion_id)+'">Reject</button></div>':''}</div>`).join(''):'<div class="notice">No assertions for this person yet.</div>';
    root.querySelectorAll('[data-review]').forEach(b=>b.onclick=()=>review(b.dataset.id,b.dataset.review));
  }
  function renderRouting(id){
    const p=routingFor(id),root=$('routing');
    if(!p){root.innerHTML='<div class="notice">No staged ingest artifacts currently reference this authoritative person ID.</div>';return}
    const rows=p.routes||[];
    root.innerHTML=rows.length?rows.map(x=>`<div class="route-row"><div><strong>${esc(x.relative_path)}</strong><small>${esc(x.source_project||x.source_name||x.job_id)}</small></div><div><span class="mono">${esc(x.effective_route)}</span><small>${esc(x.domain)} · confidence ${esc(x.confidence)}</small></div><b class="${x.needs_review?'warn':'good'}">${x.needs_review?'REVIEW':esc(x.status)}</b></div>`).join(''):'<div class="notice">Routing identity exists but has no listed artifacts.</div>';
  }
  async function refresh(){
    $('status').textContent='Loading Human Identity and routing overlay…';
    try{
      const [identity,routing]=await Promise.all([
        req('/api/identity/state'),
        req('/api/ingest/people?limit=5000').catch(e=>({ok:false,people:[],summary:{},error:e.message}))
      ]);
      state.identity=identity;state.routing=routing;
      if(state.selected&&!identity.people.some(x=>x.person_id===state.selected))state.selected=null;
      if(!state.selected&&identity.people.length)state.selected=identity.people[0].person_id;
      renderMetrics();renderPeople();
      if(state.selected)await selectPerson(state.selected);else{$('assertions').innerHTML='<div class="notice">No person selected.</div>';$('routing').innerHTML='<div class="notice">Create or select a person to inspect routing overlays.</div>'}
      $('mode').textContent='LIVE · IDENTITY';$('status').textContent=routing.ok===false?'Human Identity live. Ingest routing overlay unavailable: '+routing.error:'Human Identity and ingest routing overlay loaded.';
    }catch(e){$('mode').textContent='ERROR';$('status').textContent='Human Identity unavailable: '+e.message}
  }
  async function createPerson(){
    try{
      const body={display_name:$('new-name').value,relationship_role:$('new-role').value};
      if($('new-id').value.trim())body.person_id=$('new-id').value.trim();
      const d=await req('/api/identity/people',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      $('new-name').value='';$('new-id').value='';state.selected=d.person.person_id;await refresh();
    }catch(e){$('status').textContent='Create person failed: '+e.message}
  }
  async function addAssertion(){
    const p=selectedPerson();if(!p)return;
    try{
      const body={person_id:p.person_id,subject_key:$('assert-key').value,value:jsonOrText($('assert-value').value),evidence_class:$('assert-class').value,source_actor:$('assert-source').value,source_ref:$('assert-ref').value||null,confidence:Number($('assert-confidence').value)};
      await req('/api/identity/assertions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      $('assert-key').value='';$('assert-value').value='';$('assert-ref').value='';await refresh();
    }catch(e){$('status').textContent='Add assertion failed: '+e.message}
  }
  async function review(id,action){
    try{
      const body={action,reviewer:state.selected||'owner-admin',note:''};
      if(action==='corrected'){
        const raw=window.prompt('Corrected value (JSON or plain text)');
        if(raw===null)return;body.corrected_value=jsonOrText(raw);
      }
      if(action==='partial')body.note=window.prompt('Optional context for what is partially true','')||'';
      await req('/api/identity/assertions/'+encodeURIComponent(id)+'/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      await refresh();
    }catch(e){$('status').textContent='Review failed: '+e.message}
  }
  $('refresh').onclick=refresh;$('create-person').onclick=createPerson;$('add-assertion').onclick=addAssertion;refresh();
})();
