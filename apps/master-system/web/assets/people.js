(() => {
  const $=id=>document.getElementById(id);
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let state={identity:{people:[],summary:{},mentions:[]},mentionInventory:null,routing:{summary:{}},selectedRouting:null,selected:null,access:null,pendingMentionCreate:null};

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
  function humanKey(value){
    return String(value||'')
      .replace(/[._-]+/g,' ')
      .replace(/\b\w/g,letter=>letter.toUpperCase());
  }
  function routingFor(personId){
    const item=state.selectedRouting;
    return item&&item.person_ref===personId?item:null;
  }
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
    root.innerHTML=rows.length?rows.map(p=>`<button class="person-card${p.person_id===state.selected?' active':''}" data-person="${esc(p.person_id)}"><strong>${esc(p.display_name)}</strong><span>${esc(String(p.relationship_role||'person').replaceAll('_',' '))} · ${esc((p.authority_mode||'self_controlled').replaceAll('_',' '))}</span><small>${p.assertion_count||0} evidence item(s) · ${p.pending_review||0} pending</small></button>`).join(''):'<div class="notice">No confirmed people yet. Use the discovered-from-ingest candidates above instead of retyping names by hand.</div>';
    root.querySelectorAll('[data-person]').forEach(b=>b.onclick=()=>selectPerson(b.dataset.person));
    populateRelationshipTargets();
  }
  async function selectPerson(id){
    state.selected=id;renderPeople();
    try{
      const [d,projection,access,routing]=await Promise.all([
        req('/api/identity/people/'+encodeURIComponent(id)),
        req('/api/identity/profile?person_id='+encodeURIComponent(id)),
        req('/api/identity/access?person_id='+encodeURIComponent(id)),
        req('/api/ingest/people?person_ref='+encodeURIComponent(id)+'&limit=100&offset=0')
          .catch(e=>({ok:false,people:[],summary:{},error:e.message,total:0,next_offset:null}))
      ]);
      state.access=access;
      const routeGroup=(routing.people||[]).find(x=>x.person_ref===id)||{
        person_ref:id,routes:[],artifact_count:0
      };
      routeGroup.total=routing.total||0;
      routeGroup.next_offset=routing.next_offset;
      routeGroup.routing_error=routing.ok===false?routing.error:null;
      state.selectedRouting=routeGroup;
      const p=d.person||{};$('person-title').textContent=p.display_name||id;
      $('person-meta').innerHTML=`<b>${esc(String(p.relationship_role||'person').replaceAll('_',' '))}</b> · ${esc((p.authority_mode||'self_controlled').replaceAll('_',' '))} · status ${esc(String(p.status||'active').replaceAll('_',' '))}`;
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
    const resolved=rows.map(([key,item])=>`<div class="assertion"><strong>${esc(humanKey(key))}</strong><span>${esc(valueText(item.value))}</span><small>${esc(String(item.evidence_class||'evidence').replaceAll('_',' '))} · ${esc(String(item.review_state||'').replaceAll('_',' '))} · ${esc(item.candidate_count)} candidate(s)</small></div>`).join('');
    const conflictHtml=conflicts.map(item=>`<div class="assertion pending"><strong>Unresolved · ${esc(humanKey(item.subject_key))}</strong><span>${esc(valueText(item.value))}</span><small>confidence ${esc(item.confidence)}</small></div>`).join('');
    root.innerHTML=resolved+conflictHtml||'<div class="notice">No current profile values yet. Add evidence below.</div>';
  }

  function renderAssertions(rows,access=state.access||{}){
    const root=$('assertions');
    const permissions=new Set(access.permissions||[]);
    const canValidate=Boolean(access.self_access)||permissions.has('validate')||permissions.has('administer');
    const canCorrect=Boolean(access.self_access)||permissions.has('correct')||permissions.has('administer');
    root.innerHTML=rows.length?rows.map(a=>{
      let actions='';
      let correction='';
      if(a.review_state==='pending'&&canValidate){
        actions='<div class="actions"><button class="btn" data-review="confirmed" data-id="'+esc(a.assertion_id)+'">Confirm</button><button class="btn" data-review="partial" data-id="'+esc(a.assertion_id)+'">Partially true</button>'+(canCorrect?'<button class="btn" data-open-correction="'+esc(a.assertion_id)+'">Correct</button>':'')+'<button class="btn" data-review="outdated" data-id="'+esc(a.assertion_id)+'">Outdated</button><button class="btn" data-review="rejected" data-id="'+esc(a.assertion_id)+'">Reject</button></div>';
        if(canCorrect){
          correction='<div class="field section" data-correction-panel="'+esc(a.assertion_id)+'" hidden><label>Corrected value</label><textarea data-correction-value="'+esc(a.assertion_id)+'" placeholder="What should this say instead?">'+esc(valueText(a.value))+'</textarea><div class="actions"><button class="btn primary" data-save-correction="'+esc(a.assertion_id)+'">Save correction</button><button class="btn" data-cancel-correction="'+esc(a.assertion_id)+'">Cancel</button></div></div>';
        }
      }
      return `<div class="assertion ${esc(a.review_state)}"><strong>${esc(humanKey(a.subject_key))}</strong><span>${esc(valueText(a.value))}</span><small>${esc(String(a.evidence_class||'evidence').replaceAll('_',' '))} · ${esc(String(a.review_state||'').replaceAll('_',' '))} · confidence ${esc(a.confidence)}</small>${actions}${correction}<details class="advanced"><summary>Provenance details</summary><small>${a.source_ref?'source '+esc(a.source_ref)+' · ':''}${a.supersedes_id?'supersedes '+esc(a.supersedes_id):''} · internal key ${esc(a.subject_key)}</small></details></div>`;
    }).join(''):'<div class="notice">No assertions for this person yet.</div>';
    root.querySelectorAll('[data-review]').forEach(b=>b.onclick=()=>review(b.dataset.id,b.dataset.review));
    root.querySelectorAll('[data-open-correction]').forEach(b=>b.onclick=()=>openCorrection(b.dataset.openCorrection));
    root.querySelectorAll('[data-save-correction]').forEach(b=>b.onclick=()=>saveCorrection(b.dataset.saveCorrection));
    root.querySelectorAll('[data-cancel-correction]').forEach(b=>b.onclick=()=>closeCorrection(b.dataset.cancelCorrection));
  }

  function openCorrection(id){
    const panel=document.querySelector('[data-correction-panel="'+CSS.escape(id)+'"]');
    if(!panel)return;
    panel.hidden=false;
    panel.querySelector('textarea')?.focus();
  }
  function closeCorrection(id){
    const panel=document.querySelector('[data-correction-panel="'+CSS.escape(id)+'"]');
    if(panel)panel.hidden=true;
  }
  async function saveCorrection(id){
    const input=document.querySelector('[data-correction-value="'+CSS.escape(id)+'"]');
    const value=String(input?.value||'').trim();
    if(!value){$('status').textContent='Enter the corrected value first.';return}
    await review(id,'corrected',{corrected_value:value,note:'Owner correction from People evidence review'});
  }
  function renderRelationships(rows){
    const root=$('relationships');
    if(!root)return;
    root.innerHTML=rows.length?rows.map(r=>{
      const grantee=(state.identity.people||[]).find(x=>x.person_id===r.source_person_id);
      const subject=(state.identity.people||[]).find(x=>x.person_id===r.target_person_id);
      return `<div class="assertion"><strong>${esc(grantee?.display_name||'Unknown person')} → ${esc(subject?.display_name||'Unknown profile')}</strong><span>${esc(String(r.role||'relationship').replaceAll('_',' '))} · ${esc((r.permissions||[]).map(x=>String(x).replaceAll('_',' ')).join(' · '))}</span><small>${esc(String(r.status||'active').replaceAll('_',' '))}</small><details class="advanced"><summary>Provenance details</summary><small>${esc(r.provenance)} · relationship ${esc(r.relationship_id)}</small></details></div>`;
    }).join(''):'<div class="notice">No relationships recorded for this person.</div>';
  }
  async function addRelationship(){
    const subject=selectedPerson();if(!subject)return;
    const grantee=$('rel-target').value;if(!grantee)return;
    try{
      const permissions=Array.from(document.querySelectorAll('[data-rel-permission]:checked'))
        .map(input=>input.dataset.relPermission)
        .filter(Boolean);
      if(!permissions.length){
        $('status').textContent='Choose at least one access right.';
        return;
      }
      await req('/api/identity/relationships',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
        source_person_id:grantee,target_person_id:subject.person_id,role:$('rel-role').value,
        permissions,provenance:$('rel-provenance').value
      })});
      await refresh();
      $('status').textContent='Profile access grant saved.';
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
    const options=people.map(p=>'<option value="'+esc(p.person_id)+'">'+esc(p.display_name)+' · '+esc(String(p.relationship_role||'person').replaceAll('_',' '))+'</option>').join('');
    const unresolved=mentions.filter(m=>m.status==='unresolved');
    const settled=mentions.filter(m=>m.status!=='unresolved');
    const groups=new Map();
    for(const mention of unresolved){
      const key=String(mention.normalized_text||mention.raw_text||'').trim().toLowerCase()||mention.mention_id;
      if(!groups.has(key))groups.set(key,[]);
      groups.get(key).push(mention);
    }
    const grouped=[...groups.values()].sort((a,b)=>b.length-a.length||String(a[0]?.raw_text||'').localeCompare(String(b[0]?.raw_text||'')));
    const unresolvedHtml=grouped.map(rows=>{
      const seed=rows[0];
      const roles=[...new Set(rows.map(x=>x.relationship_role).filter(Boolean))];
      const sourceRefs=[...new Set(rows.map(x=>x.source_ref).filter(Boolean))];
      const paths=[...new Set(rows.map(x=>(x.provenance||{}).relative_path).filter(Boolean))];
      const examples=rows.slice(0,8).map(m=>{
        const p=m.provenance||{};
        return '<small>• '+esc(p.relative_path||m.source_ref||m.mention_id)+' · '+esc(m.relationship_role||'related')+' · confidence '+esc(m.confidence)+'</small>';
      }).join('');
      const remainder=rows.length>8?'<small>… '+esc(rows.length-8)+' more exact occurrence(s)</small>':'';
      const groupAction=
        '<button class="btn primary" data-resolve-exact="'+esc(seed.mention_id)+'">Resolve all exact matches</button>';
      return '<div class="assertion pending mention-group">'+
        '<strong>'+esc(seed.raw_text)+' · '+esc(rows.length)+' unresolved occurrence'+(rows.length===1?'':'s')+'</strong>'+
        '<span>exact normalized group · roles '+esc(roles.join(', ')||'—')+' · '+esc(sourceRefs.length)+' source artifact'+(sourceRefs.length===1?'':'s')+'</span>'+
        '<small>'+esc(paths.slice(0,5).join(' · ')||sourceRefs.slice(0,5).join(' · ')||'no path metadata')+'</small>'+
        '<div class="actions"><select data-group-person="'+esc(seed.mention_id)+'"><option value="">Choose canonical person…</option>'+options+'</select>'+
        '<button class="btn" data-resolve-mention="'+esc(seed.mention_id)+'" data-group-seed="true">Merge one occurrence</button>'+
        groupAction+
        '<button class="btn" data-create-mention-person="'+esc(seed.mention_id)+'" data-mention-name="'+esc(seed.raw_text)+'">Create new person</button>'+
        '<button class="btn" data-reject-mention="'+esc(seed.mention_id)+'">Reject seed occurrence</button></div>'+
        '<details><summary>Source occurrences</summary><div class="section">'+examples+remainder+'</div></details>'+
      '</div>';
    }).join('');
    const settledHtml=settled.map(m=>{
      const resolved=people.find(p=>p.person_id===m.resolved_person_id);
      const provenance=m.provenance||{};
      return '<div class="assertion"><strong>'+esc(m.raw_text)+'</strong><span>'+esc(m.relationship_role)+' · confidence '+esc(m.confidence)+' · '+esc(m.status)+'</span><small>'+(resolved?'resolved to '+esc(resolved.display_name):m.resolution_basis?esc(m.resolution_basis):esc(m.status))+' · source '+esc(m.source_kind)+' / '+esc(m.source_ref)+'</small><small>'+esc(provenance.relative_path||provenance.origin||'')+'</small></div>';
    }).join('');
    const inventory=state.mentionInventory;
    root.innerHTML=(unresolvedHtml||'<div class="notice good">No unresolved mentions in the loaded review window.</div>')+
      (settledHtml?'<details class="section"><summary>Resolved / rejected mentions in loaded pages ('+esc(settled.length)+' shown)</summary><div class="assertions section">'+settledHtml+'</div></details>':'');
    const more=$('mentions-more');
    if(more){
      more.hidden=!inventory || inventory.next_offset===null || inventory.next_offset===undefined;
      more.textContent=more.hidden
        ? 'All mentions shown'
        : 'Load more · showing '+mentions.length+' of '+inventory.total;
    }
    root.querySelectorAll('[data-resolve-mention]').forEach(b=>b.onclick=()=>resolveMention(b.dataset.resolveMention));
    root.querySelectorAll('[data-resolve-exact]').forEach(b=>b.onclick=()=>resolveExactMentions(b.dataset.resolveExact));
    root.querySelectorAll('[data-create-mention-person]').forEach(b=>b.onclick=()=>createPersonFromMention(b.dataset.createMentionPerson,b.dataset.mentionName));
    root.querySelectorAll('[data-reject-mention]').forEach(b=>b.onclick=()=>rejectMention(b.dataset.rejectMention));
  }

  function renderRouting(id){
    const p=routingFor(id),root=$('routing'),more=$('routing-more');
    if(!p){
      root.innerHTML='<div class="notice">No ingest routing data is loaded for this person.</div>';
      if(more)more.hidden=true;
      return;
    }
    if(p.routing_error){
      root.innerHTML='<div class="notice">Ingest routing overlay unavailable: '+esc(p.routing_error)+'</div>';
      if(more)more.hidden=true;
      return;
    }
    const rows=p.routes||[];
    root.innerHTML=rows.length?rows.map(x=>{
      const destination=String(x.effective_domain||x.domain||'unclassified').replaceAll('_',' ');
      const stateLabel=x.needs_review?'NEEDS REVIEW':String(x.status||'working').replaceAll('_',' ');
      return `<div class="route-row"><div><strong>${esc(x.relative_path)}</strong><small>${esc(x.source_project||x.source_name||x.job_id)}</small></div><div><strong>${esc(destination)}</strong><small>confidence ${esc(x.confidence)} · ${esc(x.artifact_type||'artifact')}</small></div><b class="${x.needs_review?'warn':'good'}">${esc(stateLabel)}</b></div>`;
    }).join(''):'<div class="notice">This person currently has no ingest-linked artifacts.</div>';
    if(more){
      more.hidden=p.next_offset===null||p.next_offset===undefined;
      more.textContent=more.hidden
        ? 'All linked artifacts shown'
        : 'Load more · showing '+rows.length+' of '+(p.total??rows.length);
    }
  }

  async function loadMoreMentions(){
    const inventory=state.mentionInventory;
    if(!inventory || inventory.next_offset===null || inventory.next_offset===undefined)return;
    try{
      const page=await req(
        '/api/identity/mentions?limit=100&offset='
        +encodeURIComponent(inventory.next_offset)
      );
      state.identity.mentions=[
        ...(state.identity.mentions||[]),
        ...(page.mentions||[])
      ];
      state.mentionInventory={
        ...page,
        offset:0,
        mentions:state.identity.mentions
      };
      renderMentions();
    }catch(e){
      $('status').textContent='Could not load more identity mentions: '+e.message;
    }
  }

  async function loadMoreRouting(){
    const id=state.selected,p=state.selectedRouting;
    if(!id||!p||p.next_offset===null||p.next_offset===undefined)return;
    try{
      const page=await req('/api/ingest/people?person_ref='+encodeURIComponent(id)
        +'&limit=100&offset='+encodeURIComponent(p.next_offset));
      const group=(page.people||[]).find(x=>x.person_ref===id)||{routes:[]};
      state.selectedRouting={
        ...p,
        routes:[...(p.routes||[]),...(group.routes||[])],
        total:page.total??p.total,
        next_offset:page.next_offset
      };
      renderRouting(id);
    }catch(e){$('status').textContent='Could not load more ingest-linked artifacts: '+e.message}
  }

  async function refresh(){
    $('status').textContent='Loading Human Identity and routing overlay…';
    try{
      const [identity,mentions,routing]=await Promise.all([
        req('/api/identity/state'),
        req('/api/identity/mentions?limit=100&offset=0')
          .catch(e=>({ok:false,mentions:[],total:0,next_offset:null,error:e.message})),
        req('/api/ingest/people?limit=1&offset=0').catch(e=>({ok:false,summary:{},error:e.message}))
      ]);
      identity.mentions=mentions.mentions||[];
      state.identity=identity;
      state.mentionInventory=mentions;
      state.routing={summary:routing.summary||{}};
      if(state.selected&&!identity.people.some(x=>x.person_id===state.selected))state.selected=null;
      if(!state.selected&&identity.people.length)state.selected=identity.people[0].person_id;
      renderMetrics();renderPeople();renderMentions();
      if(state.selected)await selectPerson(state.selected);else{$('profile').innerHTML='<div class="notice">No person selected.</div>';$('assertions').innerHTML='<div class="notice">No person selected.</div>';$('relationships').innerHTML='<div class="notice">No person selected.</div>';$('routing').innerHTML='<div class="notice">Create or select a person to inspect routing overlays.</div>';populateRelationshipTargets()}
      $('mode').textContent='LIVE · IDENTITY';$('status').textContent=routing.ok===false?'Human Identity live. Ingest routing counts unavailable: '+routing.error:'Human Identity loaded · '+(identity.summary?.people||0)+' confirmed people · '+(identity.summary?.unresolved_mentions||0)+' discovered names need resolution.';
    }catch(e){$('mode').textContent='ERROR';$('status').textContent='Human Identity unavailable: '+e.message}
  }
  async function createPerson(){
    const displayName=$('new-name').value.trim();
    if(!displayName){$('status').textContent='Enter a display name first.';return}
    try{
      const body={
        display_name:displayName,
        relationship_role:$('new-role').value,
        authority_mode:$('new-authority').value
      };
      if($('new-id').value.trim())body.person_id=$('new-id').value.trim();
      let d;
      if(state.pendingMentionCreate){
        body.actor='owner-admin';
        body.note='Canonical person created from unresolved ingest mention';
        d=await req(
          '/api/identity/mentions/'+encodeURIComponent(state.pendingMentionCreate)+'/create',
          {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}
        );
        state.selected=d.person?.person?.person_id||d.mention?.resolved_person_id||null;
        state.pendingMentionCreate=null;
      }else{
        d=await req('/api/identity/people',{
          method:'POST',
          headers:{'Content-Type':'application/json'},
          body:JSON.stringify(body)
        });
        state.selected=d.person.person_id;
      }
      $('new-name').value='';
      $('new-id').value='';
      $('create-person').textContent='Create person';
      await refresh();
      $('status').textContent='Canonical person saved.';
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
    const select=document.querySelector('[data-mention-person="'+CSS.escape(mentionId)+'"]')||
      document.querySelector('[data-group-person="'+CSS.escape(mentionId)+'"]');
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

  async function resolveExactMentions(mentionId){
    const select=document.querySelector('[data-group-person="'+CSS.escape(mentionId)+'"]');
    const personId=select?.value||'';
    if(!personId){$('status').textContent='Choose a canonical person for the exact-match group first.';return}
    const seed=(state.identity.mentions||[]).find(x=>x.mention_id===mentionId);
    const label=seed?.raw_text||'this exact mention';
    if(!window.confirm('Resolve all unresolved exact occurrences of "'+label+'" to the selected canonical person? MSC will match only the same normalized mention text across the full Identity store, including occurrences not loaded on this page.'))return;
    try{
      const result=await req('/api/identity/mentions/'+encodeURIComponent(mentionId)+'/resolve-exact',{
        method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({person_id:personId,actor:'owner-admin',note:'Resolved exact historical mention group from People workspace'})
      });
      await refresh();
      $('status').textContent='Resolved '+(result.resolved_count||0)+' exact mention(s) to canonical Human Identity · '+(result.ingest_reprojection_artifact_count||0)+' ingest artifact(s) scheduled for reprojection.';
    }catch(e){$('status').textContent='Exact-group mention resolution failed: '+e.message}
  }

  function createPersonFromMention(mentionId,rawName){
    state.pendingMentionCreate=mentionId;
    $('new-name').value=String(rawName||'').trim();
    $('new-role').value='household_member';
    $('new-authority').value='self_controlled';
    $('new-id').value='';
    $('create-person').textContent='Create person + resolve mention';
    $('status').textContent='Review the prefilled person details, then create the canonical identity.';
    $('new-name').closest('.card')?.scrollIntoView({behavior:'smooth',block:'start'});
    $('new-name').focus();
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
  async function review(id,action,extra={}){
    try{
      const body={
        action,
        reviewer:state.identity.session_actor?.person_id||'local-dev',
        note:action==='partial'
          ? 'Owner marked this evidence partially true'
          : 'Owner decision from People evidence review',
        ...extra
      };
      await req('/api/identity/assertions/'+encodeURIComponent(id)+'/review',{
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify(body)
      });
      await refresh();
      $('status').textContent='Evidence review saved.';
    }catch(e){$('status').textContent='Review failed: '+e.message}
  }
  $('refresh').onclick=refresh;$('create-person').onclick=createPerson;$('add-alias').onclick=addAlias;$('add-assertion').onclick=addAssertion;$('add-relationship').onclick=addRelationship;$('routing-more').onclick=loadMoreRouting;$('mentions-more').onclick=loadMoreMentions;refresh();
})();
