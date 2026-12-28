(() => {
  const $=id=>document.getElementById(id);
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let state={medical:{summary:{},event_types:[],source_kinds:[]},identity:{people:[]},timeline:null,personId:null};
  async function req(url,opts={}){
    const r=await fetch(url,{cache:'no-store',...opts});let p={};try{p=await r.json()}catch(_){}
    if(!r.ok)throw new Error(p.detail||p.error||('HTTP '+r.status));return p;
  }
  const post=(url,body)=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  function parseObject(raw){const text=String(raw||'').trim();if(!text)return {};const value=JSON.parse(text);if(!value||Array.isArray(value)||typeof value!=='object')throw new Error('Structured data must be a JSON object');return value}
  const summaryFields=[['m-events','events'],['m-active','active_events'],['m-people','people'],
    ['m-attachments','attachments'],['m-grants','access_grants'],['m-audit','audit_events']];
  function renderSummary(summary){
    const valid=summary&&typeof summary==='object'&&!Array.isArray(summary)&&
      summaryFields.every(([,key])=>Object.hasOwn(summary,key)&&Number.isSafeInteger(summary[key])&&summary[key]>=0)&&
      summary.active_events<=summary.events&&summary.people<=summary.events;
    for(const [id,key] of summaryFields)$(id).textContent=valid?summary[key]:'—';
  }
  function renderState(){
    renderSummary(state.medical?.summary);
    $('event-type').innerHTML=(state.medical.event_types||[]).map(x=>`<option value="${esc(x)}">${esc(x.replaceAll('_',' '))}</option>`).join('');
    $('source-kind').innerHTML=(state.medical.source_kinds||[]).map(x=>`<option value="${esc(x)}">${esc(x.replaceAll('_',' '))}</option>`).join('');
    const people=state.identity.people||[];
    const options=people.map(p=>`<option value="${esc(p.person_id)}">${esc(p.display_name)} · ${esc(p.person_id)}</option>`).join('');
    $('person').innerHTML=options;
    $('grantee').innerHTML=people.filter(p=>p.person_id!==state.personId).map(p=>`<option value="${esc(p.person_id)}">${esc(p.display_name)} · ${esc(p.person_id)}</option>`).join('');
    if(state.personId && people.some(p=>p.person_id===state.personId))$('person').value=state.personId;
    $('add-event').disabled=!state.personId;
    $('grant-access').disabled=!state.personId||!$('grantee').value;
  }
  function renderTimeline(){
    const t=state.timeline;
    if(!t){$('timeline-title').textContent='Select a person';$('timeline').innerHTML='<div class="notice">No person selected.</div>';$('grants').innerHTML='<div class="notice">No person selected.</div>';return}
    const person=(state.identity.people||[]).find(p=>p.person_id===state.personId);
    $('timeline-title').textContent=person?.display_name||state.personId;
    $('timeline').innerHTML=(t.events||[]).length?(t.events||[]).map(e=>`<div class="medical-event ${esc(e.status)}"><strong>${esc(e.event_type.replaceAll('_',' '))} · ${esc(e.title)}</strong><span>${esc(e.event_at||e.created_at)} · ${esc(e.source_kind)}${e.provider?' · '+esc(e.provider):''}</span><small>${esc(JSON.stringify(e.data))}</small><small>${e.source_ref?'source '+esc(e.source_ref)+' · ':''}confidence ${esc(e.confidence)} · ${esc(e.status)}</small><small class="mono">${esc(e.event_id)}${e.supersedes_id?' · supersedes '+esc(e.supersedes_id):''}</small>${e.status==='active'?'<div class="actions"><button class="btn" data-correct="'+esc(e.event_id)+'">Correct event</button></div>':''}</div>`).join(''):'<div class="notice">No medical events for this person yet.</div>';
    document.querySelectorAll('[data-correct]').forEach(b=>b.onclick=()=>correctEvent(b.dataset.correct));
    $('grants').innerHTML=(t.access_grants||[]).length?(t.access_grants||[]).map(g=>`<div class="grant"><strong>${esc(g.grantee_person_id)} · ${esc(g.scope)}</strong><span>${esc((g.permissions||[]).join(', '))}</span><small>${esc(g.provenance)} · ${esc(g.status)}</small></div>`).join(''):'<div class="notice">No cross-person medical grants recorded.</div>';
  }
  let readRevision=0;
  function clearTimeline(message){
    state.timeline=null;
    const person=(state.identity.people||[]).find(p=>p.person_id===state.personId);
    $('timeline-title').textContent=person?.display_name||state.personId||'Select a person';
    for(const id of ['timeline','grants']) $(id).innerHTML='<div class="notice">'+esc(message)+'</div>';
    $('add-event').disabled=true;
    $('grant-access').disabled=true;
  }
  async function refresh(){
    const revision=++readRevision;
    state.medical={...state.medical,summary:null};
    renderSummary(null);
    clearTimeline('Loading medical timeline…');
    $('mode').textContent='LOADING';
    $('status').textContent='Refreshing Medical Node…';
    try{
      const [medical,identity]=await Promise.all([req('/api/medical/state'),req('/api/identity/state')]);
      if(revision!==readRevision)return;
      state.medical=medical;state.identity=identity;
      if(state.personId&&!identity.people.some(p=>p.person_id===state.personId)){state.personId=null;state.timeline=null}
      if(!state.personId&&identity.people.length)state.personId=identity.people[0].person_id;
      renderState();
      if(state.personId){
        if(!await loadTimeline(false,revision))return;
      }else renderTimeline();
      if(revision!==readRevision)return;
      $('mode').textContent='LIVE · PRIVATE';$('status').textContent='Medical Node live. Records remain source-attributed and identity-scoped.';
    }catch(e){
      if(revision!==readRevision)return;
      state.medical={...state.medical,summary:null};renderSummary(null);
      clearTimeline('Selected medical timeline unavailable.');
      $('mode').textContent='ERROR';$('status').textContent='Medical Node unavailable: '+e.message;
    }
  }
  async function loadTimeline(report=true,existingRevision=null){
    const revision=existingRevision===null?++readRevision:existingRevision;
    if(revision!==readRevision)return false;
    const personId=$('person').value||state.personId;
    state.personId=personId||null;
    clearTimeline(personId?'Loading the selected timeline…':'No person selected.');
    if(!personId)return false;
    const current=()=>revision===readRevision&&state.personId===personId;
    $('mode').textContent='LOADING';
    if(report)$('status').textContent='Loading selected medical timeline…';
    try{
      const timeline=await req('/api/medical/timeline?person_id='+encodeURIComponent(personId)+'&limit=500');
      if(!current())return false;
      state.timeline=timeline;renderState();renderTimeline();
      $('mode').textContent='LIVE · PRIVATE';
      if(report)$('status').textContent='Loaded medical timeline for '+personId+'.';
      return true;
    }catch(e){
      if(!current())return false;
      clearTimeline('Selected medical timeline unavailable.');
      $('mode').textContent='ERROR';
      $('status').textContent='Timeline load failed: '+e.message;
      return false;
    }
  }
  async function addEvent(){
    if(!state.personId)return;
    try{
      await post('/api/medical/events',{
        person_id:state.personId,event_type:$('event-type').value,title:$('event-title').value,
        event_at:$('event-at').value||null,data:parseObject($('event-data').value),
        source_kind:$('source-kind').value,source_ref:$('source-ref').value||null,
        provider:$('provider').value||null,confidence:Number($('confidence').value),
        created_by:'owner-admin'
      });
      $('event-title').value='';$('event-at').value='';$('event-data').value='';$('source-ref').value='';$('provider').value='';await refresh();
    }catch(e){$('status').textContent='Add medical event failed: '+e.message}
  }
  async function correctEvent(eventId){
    const title=window.prompt('Corrected title');if(title===null)return;
    const raw=window.prompt('Corrected structured data JSON object','{}');if(raw===null)return;
    const note=window.prompt('Correction note','')||'';
    try{
      await post('/api/medical/events/'+encodeURIComponent(eventId)+'/correct',{title,data:parseObject(raw),note,actor:'owner-admin'});await refresh();
    }catch(e){$('status').textContent='Medical correction failed: '+e.message}
  }
  async function grantAccess(){
    if(!state.personId)return;
    try{
      const permissions=$('grant-perms').value.split(',').map(x=>x.trim()).filter(Boolean);
      await post('/api/medical/access-grants',{
        subject_person_id:state.personId,grantee_person_id:$('grantee').value,
        scope:$('grant-scope').value,permissions,provenance:$('grant-provenance').value,actor:'owner-admin'
      });await refresh();
    }catch(e){$('status').textContent='Medical access grant failed: '+e.message}
  }
  $('refresh').onclick=refresh;$('load-person').onclick=()=>loadTimeline();$('person').onchange=()=>loadTimeline();$('add-event').onclick=addEvent;$('grant-access').onclick=grantAccess;refresh();
})();