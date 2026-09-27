(() => {
  const $=id=>document.getElementById(id);
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let state={identity:{people:[],summary:{}},routing:{people:[],summary:{}},selected:null,access:null};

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
  function populateRelationshipTargets(){
    const root=$('rel-target');if(!root)return;
    const rows=(state.identity.people||[]).filter(x=>x.person_id!==state.selected);
    root.innerHTML=rows.map(p=>`<option value="${esc(p.person_id)}">${esc(p.display_name)} · ${esc(p.person_id)}</option>`).join('');
    const perms=new Set(state.access?.permissions||[]);
    const canGrant=Boolean(state.access?.self_access)||perms.has('administer')||selectedPerson()?.authority_mode==='guardian_managed';
    $('add-relationship').disabled=!state.selected||!rows.length||!canGrant;
  }
  function renderMetrics(){
    const s=state.identity.summary||{},r=state.routing.summary||{};
    $('m-people').textContent=s.people??0;$('m-assertions').textContent=s.assertions??0;$('m-pending').textContent=s.pending_review??0;$('m-conflicts').textContent=s.conflicting_unresolved??0;$('m-mentions').textContent=s.unresolved_mentions??0;$('m-routing').textContent=r.people_known??0;
  }
  function renderPeople(){
    const root=$('people-grid'),rows=state.identity.people||[];
    root.innerHTML=rows.length?rows.map(p=>`<button class="person-card${p.person_id===state.selected?' active':''}" data-person="${esc(p.person_id)}"><strong>${esc(p.display_name)}</strong><span>${esc(p.relationship_role)} · ${esc((p.authority_mode||'self_controlled').replaceAll('_',' '))}</span><small>${p.assertion_count||0} assertions · ${p.pending_review||0} pending</small><small class="mono">${esc(p.person_id)}</small></button>`).join(''):'<div class="notice">No authoritative people yet. Create the first identity record here.</div>';
    root.querySelectorAll('[data-person]').forEach(b=>b.onclick=()=>selectPerson(b.dataset.person));
    populateRelationshipTargets();
  }
  async function selectPerson(id){
    state.selected=id;renderPeople();
    try{
      const [d,projection,access]=await Promise.all([
        req('/api/identity/people/'+encodeURIComponent(id)),
        req('/api/identity/profile?person_id='+encodeURIComponent(id)),
        req('/api/identity/access?person_id='+encodeURIComponent(id))
      ]);
      state.access=access;
      const p=d.person||{};$('person-title').textContent=p.display_name||id;
      $('person-meta').innerHTML=`<b>${esc(p.relationship_role)}</b> · ${esc((p.authority_mode||'self_controlled').replaceAll('_',' '))} · <span class="mono">${esc(p.person_id)}</span> · status ${esc(p.status)}`;
      const actor=access.actor_person_id||state.identity.session_actor?.person_id||null;
      const permissions=access.permissions||[];
      $('person-access').innerHTML=actor
        ? `Acting as <b>${esc(actor)}</b> · ${access.self_access?'SELF AUTHORITY':esc(permissions.join(' · ')||'no profile permissions')}`
        : `<span class="warn">This device is not bound to a Human Identity profile.</span> Bind it in Secure Connector before person-scoped edits.`;
      $('assert-source').value=actor||'unbound device';
      const aliases=d.aliases||[];
      $('person-aliases').innerHTML=aliases.length
        ? aliases.map(a=>`<div class="assertion"><strong>${esc(a.alias)}</strong><small>${esc(a.source)} · normalized ${esc(a.normalized_alias)}</small></div>`).join('')
        : '<div class="notice">No aliases recorded for this person.</div>';
      $('add-alias').disabled=!state.selected;
      const canAdd=Boolean(access.self_access)||permissions.includes('add')||permissions.includes('administer');
      $('add-assertion').disabled=!canAdd;
      const firstPerson=$('assert-class').querySelector('option[value="first_person_self_attested"]');
      if(firstPerson)firstPerson.disabled=!access.self_access;
      if(!access.self_access&&$('assert-class').value==='first_person_self_attested')$('assert-class').value='observed';
      renderProfile(projection);renderAssertions(d.assertions||[],access);renderRelationships(d.relationships||[]);renderRouting(id);populateRelationshipTargets();
    }catch(e){state.access=null;$('add-assertion').disabled=true;$('status').textContent='Identity load failed: '+e.message}
  }
  function valueText(v){return typeof v==='string'?v:JSON.stringify(v)}
  function renderProfile(projection){
    const root=$('profile');if(!root)return;
    const rows=Object.entries(projection?.profile||{});
    const conflicts=projection?.unresolved_conflicts||[];
    const resolved=rows.map(([key,item])=>`<div class="assertion"><strong>${esc(key)}</strong><span>${esc(valueText(item.value))}</span><small>${esc(item.evidence_class)} · ${esc(item.review_state)} · source ${esc(item.source_actor)} · candidates ${esc(item.candidate_count)}</small></div>`).join('');
    const conflictHtml=conflicts.map(item=>`<div class="assertion pending"><strong>UNRESOLVED · ${esc(item.subject_key)}</strong><span>${esc(valueText(item.value))}</span><small>${esc(item.source_actor)} · confidence ${esc(item.confidence)}</small></div>`).join('');
    root.innerHTML=resolved+conflictHtml||'<div class="notice">No current profile values yet. Add evidence below.</div>';
  }

  function renderAssertions(rows,access=state.access||{}){
    const root=$('assertions');
    const permissions=new Set(access.permissions||[]);
    const canValidate=Boolean(access.self_access)||permissions.has('validate')||permissions.has('administer');
    const canCorrect=Boolean(access.self_access)||permissions.has('correct')||permissions.has('administer');
    root.innerHTML=rows.length?rows.map(a=>{
      let actions='';
      if(a.review_state==='pending'&&canValidate){
        actions='<div class="actions"><button class="btn" data-review="confirmed" data-id="'+esc(a.assertion_id)+'">Confirm</button><button class="btn" data-review="partial" data-id="'+esc(a.assertion_id)+'">Partially true</button>'+(canCorrect?'<button class="btn" data-review="corrected" data-id="'+esc(a.assertion_id)+'">Correct</button>':'')+'<button class="btn" data-review="outdated" data-id="'+esc(a.assertion_id)+'">Outdated</button><button class="btn" data-review="rejected" data-id="'+esc(a.assertion_id)+'">Reject</button></div>';
      }
      return `<div class="assertion ${esc(a.review_state)}"><strong>${esc(a.subject_key)}</strong><span>${esc(valueText(a.value))}</span><small>${esc(a.evidence_class)} · ${esc(a.review_state)} · confidence ${esc(a.confidence)} · source ${esc(a.source_actor)}</small><small>${a.source_ref?'ref '+esc(a.source_ref)+' · ':''}${a.supersedes_id?'supersedes '+esc(a.supersedes_id):''}</small>${actions}</div>`;
    }).join(''):'<div class="notice">No assertions for this person yet.</div>';
    root.querySelectorAll('[data-review]').forEach(b=>b.onclick=()=>review(b.dataset.id,b.dataset.review));
  }
  function renderRelationships(rows){
    const root=$('relationships');
    if(!root)return;
    root.innerHTML=rows.length?rows.map(r=>{
      const grantee=(state.identity.people||[]).find(x=>x.person_id===r.source_person_id);
      const subject=(state.identity.people||[]).find(x=>x.person_id===r.target_person_id);
      return `<div class="assertion"><strong>${esc(grantee?.display_name||r.source_person_id)} → ${esc(subject?.display_name||r.target_person_id)}</strong><span>${esc(r.role)} · ${esc((r.permissions||[]).join(', '))}</span><small>${esc(r.provenance)} · ${esc(r.status)} · source/grantee ${esc(r.source_person_id)} · target/subject ${esc(r.target_person_id)}</small><small class="mono">${esc(r.relationship_id)}</small></div>`;
    }).join(''):'<div class="notice">No relationships recorded for this person.</div>';
  }
  async function addRelationship(){
    const subject=selectedPerson();if(!subject)return;
    const grantee=$('rel-target').value;if(!grantee)return;
    try{
      const permissions=$('rel-perms').value.split(',').map(x=>x.trim()).filter(Boolean);
      await req('/api/identity/relationships',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
        source_person_id:grantee,target_person_id:subject.person_id,role:$('rel-role').value,
        permissions,provenance:$('rel-provenance').value
      })});
      await refresh();
    }catch(e){$('status').textContent='Add access grant failed: '+e.message}
  }

  function renderMentions(){
    const root=$('mentions');if(!root)return;
    const mentions=state.identity.mentions||[];
    if(!mentions.length){
      root.innerHTML='<div class="notice">No ingest-discovered person mentions yet.</div>';
      return;
    }
    const people=state.identity.people||[];
    root.innerHTML=mentions.map(m=>{
      const resolved=people.find(p=>p.person_id===m.resolved_person_id);
      const provenance=m.provenance||{};
      const options=people.map(p=>`<option value="${esc(p.person_id)}">${esc(p.display_name)} · ${esc(p.person_id)}</option>`).join('');
      const actions=m.status==='unresolved'
        ? `<div class="actions"><select data-mention-person="${esc(m.mention_id)}"><option value="">Choose person…</option>${options}</select><button class="btn primary" data-resolve-mention="${esc(m.mention_id)}">Merge into person</button><button class="btn" data-create-mention-person="${esc(m.mention_id)}" data-mention-name="${esc(m.raw_text)}">Create new person</button><button class="btn" data-reject-mention="${esc(m.mention_id)}">Reject mention</button></div>`
        : '';
      return `<div class="assertion ${m.status==='unresolved'?'pending':''}"><strong>${esc(m.raw_text)}</strong><span>${esc(m.relationship_role)} · confidence ${esc(m.confidence)} · ${esc(m.status)}</span><small>${resolved?'resolved to '+esc(resolved.display_name):m.resolution_basis?esc(m.resolution_basis):'awaiting owner resolution'} · source ${esc(m.source_kind)} / ${esc(m.source_ref)}</small><small>${esc(provenance.relative_path||provenance.origin||'')}</small>${actions}</div>`;
    }).join('');
    root.querySelectorAll('[data-resolve-mention]').forEach(b=>b.onclick=()=>resolveMention(b.dataset.resolveMention));
    root.querySelectorAll('[data-create-mention-person]').forEach(b=>b.onclick=()=>createPersonFromMention(b.dataset.createMentionPerson,b.dataset.mentionName));
    root.querySelectorAll('[data-reject-mention]').forEach(b=>b.onclick=()=>rejectMention(b.dataset.rejectMention));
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
      renderMetrics();renderPeople();renderMentions();
      if(state.selected)await selectPerson(state.selected);else{$('profile').innerHTML='<div class="notice">No person selected.</div>';$('assertions').innerHTML='<div class="notice">No person selected.</div>';$('relationships').innerHTML='<div class="notice">No person selected.</div>';$('routing').innerHTML='<div class="notice">Create or select a person to inspect routing overlays.</div>';populateRelationshipTargets()}
      $('mode').textContent='LIVE · IDENTITY';$('status').textContent=routing.ok===false?'Human Identity live. Ingest routing overlay unavailable: '+routing.error:'Human Identity and ingest routing overlay loaded.';
    }catch(e){$('mode').textContent='ERROR';$('status').textContent='Human Identity unavailable: '+e.message}
  }
  async function createPerson(){
    try{
      const body={display_name:$('new-name').value,relationship_role:$('new-role').value,authority_mode:$('new-authority').value};
      if($('new-id').value.trim())body.person_id=$('new-id').value.trim();
      const d=await req('/api/identity/people',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      $('new-name').value='';$('new-id').value='';state.selected=d.person.person_id;await refresh();
    }catch(e){$('status').textContent='Create person failed: '+e.message}
  }
  async function addAlias(){
    const p=selectedPerson();if(!p)return;
    const alias=$('new-alias').value.trim();
    if(!alias){$('status').textContent='Enter an alias first.';return}
    try{
      await req('/api/identity/people/'+encodeURIComponent(p.person_id)+'/aliases',{
        method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({alias,source:'owner_declared'})
      });
      $('new-alias').value='';
      await refresh();
      $('status').textContent='Alias saved. Future exact ingest mentions can resolve to this person.';
    }catch(e){$('status').textContent='Add alias failed: '+e.message}
  }

  async function resolveMention(mentionId){
    const select=document.querySelector('[data-mention-person="'+CSS.escape(mentionId)+'"]');
    const personId=select?.value||'';
    if(!personId){$('status').textContent='Choose a person for the mention first.';return}
    try{
      await req('/api/identity/mentions/'+encodeURIComponent(mentionId)+'/resolve',{
        method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({person_id:personId,actor:'owner-admin',note:'Resolved from People workspace'})
      });
      await refresh();
      $('status').textContent='Mention resolved to canonical Human Identity.';
    }catch(e){$('status').textContent='Mention resolution failed: '+e.message}
  }

  async function createPersonFromMention(mentionId,rawName){
    const displayName=window.prompt('Canonical display name for this person',rawName||'');
    if(displayName===null)return;
    if(!displayName.trim()){$('status').textContent='A display name is required.';return}
    try{
      const result=await req('/api/identity/mentions/'+encodeURIComponent(mentionId)+'/create',{
        method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({
          display_name:displayName.trim(),
          relationship_role:'household_member',
          authority_mode:'self_controlled',
          actor:'owner-admin',
          note:'Canonical person created from unresolved ingest mention'
        })
      });
      const personId=result.person?.person?.person_id||result.mention?.resolved_person_id||null;
      if(personId)state.selected=personId;
      await refresh();
      $('status').textContent='Canonical person created and ingest mention resolved.';
    }catch(e){$('status').textContent='Create person from mention failed: '+e.message}
  }

  async function rejectMention(mentionId){
    try{
      await req('/api/identity/mentions/'+encodeURIComponent(mentionId)+'/reject',{
        method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({actor:'owner-admin',note:'Rejected from People workspace'})
      });
      await refresh();
      $('status').textContent='Mention rejected; source evidence remains preserved.';
    }catch(e){$('status').textContent='Mention rejection failed: '+e.message}
  }

  async function addAssertion(){
    const p=selectedPerson();if(!p)return;
    try{
      const body={person_id:p.person_id,subject_key:$('assert-key').value,value:jsonOrText($('assert-value').value),evidence_class:$('assert-class').value,source_actor:state.identity.session_actor?.person_id||$('assert-source').value,source_ref:$('assert-ref').value||null,confidence:Number($('assert-confidence').value)};
      await req('/api/identity/assertions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      $('assert-key').value='';$('assert-value').value='';$('assert-ref').value='';await refresh();
    }catch(e){$('status').textContent='Add assertion failed: '+e.message}
  }
  async function review(id,action){
    try{
      const body={action,reviewer:state.identity.session_actor?.person_id||'local-dev',note:''};
      if(action==='corrected'){
        const raw=window.prompt('Corrected value (JSON or plain text)');
        if(raw===null)return;body.corrected_value=jsonOrText(raw);
      }
      if(action==='partial')body.note=window.prompt('Optional context for what is partially true','')||'';
      await req('/api/identity/assertions/'+encodeURIComponent(id)+'/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      await refresh();
    }catch(e){$('status').textContent='Review failed: '+e.message}
  }
  $('refresh').onclick=refresh;$('create-person').onclick=createPerson;$('add-alias').onclick=addAlias;$('add-assertion').onclick=addAssertion;$('add-relationship').onclick=addRelationship;refresh();
})();
