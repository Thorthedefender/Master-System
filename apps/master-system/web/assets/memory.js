(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const stamp = value => { if (!value) return '—'; const d = new Date(value); return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleString(); };
  const pct = value => `${Math.round(Number(value || 0) * 100)}%`;
  async function req(url, options={}) { const response = await fetch(url, {cache:'no-store', ...options}); let payload={}; try{payload=await response.json();}catch(_){} if(!response.ok) throw new Error(payload.detail||payload.error||`${response.status} ${response.statusText}`); return payload; }
  const post = (url, body={}) => req(url, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});

  const descriptions = {
    semantic:'Facts, concepts and generalized knowledge.',
    episodic:'Events and outcomes tied to experience.',
    procedural:'Reusable procedures, skills and action patterns.',
    working:'Short-lived active context scoped to a session.',
    relational:'Typed relationships between memories and entities.',
    temporal:'Order, sequence, timing and historical context.',
    provenance:'Source, lineage, origin and confidence context.'
  };
  let state=null;
  let identityPeople=[];
  let selected=new Set();
  let drawerMemory=null;

  function tagsHtml(tags){ return `<span class="tags">${(tags||[]).map(tag=>`<b>${esc(tag)}</b>`).join('')}</span>`; }
  function memoryCard(item,{selectable=false,score=false}={}){
    const checked=selected.has(item.memory_id)?'checked':'';
    const selector=selectable?`<label class="select-row"><input type="checkbox" data-select="${esc(item.memory_id)}" ${checked}> <span>Select for consolidation</span></label>`:'';
    const sourceLabel=item.source_kind==='ingest_artifact_content'
      ? 'EXTRACTED SOURCE'
      : item.source_kind==='ingest_artifact'&&item.kind==='provenance'
      ? 'PROVENANCE'
      : String(item.kind||'memory').toUpperCase();
    return `<article class="memory-card" data-memory="${esc(item.memory_id)}"><div class="memory-head"><div><strong>${esc(item.subject)}</strong><span>${esc(item.content.slice(0,320))}${item.content.length>320?'…':''}</span></div><span class="kind-pill">${esc(sourceLabel)}</span></div>${tagsHtml(item.tags)}<small>${esc(stamp(item.updated_at))} · confidence ${esc(pct(item.confidence))} · salience ${esc(pct(item.salience))}${score?` · <span class="score">score ${Number(item.retrieval_score||0).toFixed(3)}</span>`:''}</small>${selector}</article>`;
  }

  function renderHealth(health){
    const el=$('m-db-health'); if(!el)return;
    if(!health){el.textContent='UNKNOWN';el.className='value warn';return;}
    el.textContent=String(health.status||'unknown').toUpperCase();
    el.className='value '+(health.ok?'good':'bad');
  }

  function renderKinds(summary){
    const by=summary?.by_kind||{};
    $('kind-grid').innerHTML=Object.entries(descriptions).map(([kind,description])=>`<div class="kind ${Number(by[kind]||0)?'active':''}"><strong>${esc(kind.replaceAll('_',' '))}</strong><span>${Number(by[kind]||0)}</span><small>${esc(description)}</small></div>`).join('');
  }

  function renderRecent(items){
    $('recent').innerHTML=(items||[]).length?(items||[]).map(item=>memoryCard(item,{selectable:item.status==='active'})).join(''):'<div class="notice">No Memory Fabric v2 records yet.</div>';
    $('recent').querySelectorAll('[data-select]').forEach(box=>{
      box.onchange=e=>{
        e.stopPropagation();
        if(box.checked) selected.add(box.dataset.select); else selected.delete(box.dataset.select);
      };
    });
    bindMemoryCards($('recent'));
  }

  function renderEvents(events){
    $('events').innerHTML=(events||[]).length?(events||[]).slice(0,24).map(event=>`<div class="event"><strong>${esc(event.event_type)}</strong><span>${esc(event.payload?.subject||event.payload?.query||event.payload?.relation||event.memory_id||'memory event')}</span><small>${esc(stamp(event.created_at))}</small></div>`).join(''):'<div class="notice">No memory events yet.</div>';
  }

  function renderLinks(links){
    $('links').innerHTML=(links||[]).length?(links||[]).slice(0,20).map(link=>`<div class="link"><strong>${esc(link.relation)}</strong><span>${esc(link.source_id.slice(0,8))} → ${esc(link.target_id.slice(0,8))}</span><b>${Number(link.weight||0).toFixed(2)}</b></div>`).join(''):'<div class="notice">No explicit memory relationships yet.</div>';
  }

  function populateMemoryPeople(){
    const select=$('encode-person');if(!select)return;
    const current=select.value;
    select.innerHTML='<option value="">Unassigned / general</option>'
      +identityPeople.map(person=>
        '<option value="'+esc(person.person_id)+'">'
        +esc(person.display_name||person.person_id)
        +'</option>'
      ).join('');
    if(current&&identityPeople.some(person=>person.person_id===current)){
      select.value=current;
    }
  }

  function selectedRecallKinds(){
    return Array.from(document.querySelectorAll('[data-recall-kind]:checked'))
      .map(input=>input.dataset.recallKind)
      .filter(Boolean);
  }

  function renderState(data){
    state=data;
    const s=data.summary||{}, by=s.by_kind||{};
    $('m-active').textContent=s.active??0;
    $('m-archived').textContent=s.archived??0;
    $('m-links').textContent=s.links??0;
    $('m-consolidations').textContent=s.consolidations??0;
    $('m-semantic').textContent=by.semantic??0;
    $('m-episodic').textContent=by.episodic??0;
    $('m-procedural').textContent=by.procedural??0;
    renderKinds(s); renderRecent(data.recent||[]); renderEvents(data.events||[]); renderLinks(data.links||[]);
    $('status').textContent='ONLINE'; $('status').className='pill good';
  }

  async function refresh({quiet=false}={}){
    if(!quiet)$('message').textContent='Refreshing Memory Fabric…';
    try{
      const [memory,identity]=await Promise.all([
        req('/api/memory/state?limit=60'),
        req('/api/identity/state').catch(()=>({people:[]}))
      ]);
      identityPeople=identity.people||[];
      renderState(memory);
      populateMemoryPeople();
      try{renderHealth(await req('/api/memory/health'));}catch(_){renderHealth({ok:false,status:'failed'});}
      if(!quiet)$('message').textContent=`Memory Fabric online · ${state.summary.active} active records · content is hash-protected and never deleted by decay.`;
    }catch(error){
      $('status').textContent='OFFLINE'; $('status').className='pill bad'; $('message').textContent=`Memory Fabric unavailable: ${error.message}`;
    }
  }

  function bindMemoryCards(root){
    root.querySelectorAll('[data-memory]').forEach(card=>{
      card.onclick=e=>{ if(e.target.closest('input,label'))return; openMemory(card.dataset.memory); };
    });
  }

  async function openMemory(id){
    try{
      const data=await req(`/api/memory/item/${encodeURIComponent(id)}`);
      drawerMemory=data.memory;
      const item=data.memory;
      $('drawer-kind').textContent=item.kind.toUpperCase(); $('drawer-subject').textContent=item.subject;
      $('drawer-importance').textContent=pct(item.importance); $('drawer-confidence').textContent=pct(item.confidence); $('drawer-salience').textContent=pct(item.salience);
      $('drawer-access').textContent=item.access_count; $('drawer-status').textContent=item.status; $('drawer-person').textContent=item.person_ref||'—';
      $('drawer-content').textContent=item.content;
      $('drawer-meta').innerHTML=`<div class="item"><strong>Tags</strong><span>${esc((item.tags||[]).join(' · ')||'—')}</span></div><div class="item"><strong>Source</strong><span>${esc(item.source_kind||'—')} · ${esc(item.source_ref||'—')}</span></div><div class="item"><strong>Content SHA-256</strong><span class="mono">${esc(item.content_sha256||'—')}</span></div><div class="item"><strong>Session</strong><span>${esc(item.session_ref||'—')}</span></div><div class="item"><strong>Created</strong><span>${esc(stamp(item.created_at))}</span></div><div class="item"><strong>Last accessed</strong><span>${esc(stamp(item.last_accessed_at))}</span></div>`;
      $('drawer-links').innerHTML=(data.links||[]).length?(data.links||[]).map(link=>`<div class="link"><strong>${esc(link.relation)}</strong><span>${esc(link.source_id.slice(0,8))} → ${esc(link.target_id.slice(0,8))}</span><b>${Number(link.weight||0).toFixed(2)}</b></div>`).join(''):'<div class="notice">No relationships for this memory.</div>';
      $('drawer-archive').disabled=item.status==='archived';
      $('drawer').classList.add('open'); $('drawer-backdrop').classList.add('open'); $('drawer').setAttribute('aria-hidden','false');
    }catch(error){ $('message').textContent=`Could not open memory: ${error.message}`; }
  }

  function closeDrawer(){ $('drawer').classList.remove('open'); $('drawer-backdrop').classList.remove('open'); $('drawer').setAttribute('aria-hidden','true'); drawerMemory=null; }

  $('refresh').onclick=()=>refresh();
  $('verify-db').onclick=async()=>{
    $('message').textContent='Running deep Memory database verification…';
    try{
      const health=await req('/api/memory/health?deep=true');
      renderHealth(health);
      $('message').textContent=`Memory database ${health.status} · ${health.content_hashes_verified||0} content hashes verified · ${health.foreign_key_violations?.length||0} foreign-key violations.`;
    }catch(error){
      renderHealth({ok:false,status:'failed'});
      $('message').textContent=`Memory verification failed: ${error.message}`;
    }
  };
  $('backup-db').onclick=async()=>{
    $('message').textContent='Creating verified Memory SQLite backup…';
    try{
      const result=await post('/api/memory/backup',{label:'owner-ui'});
      const backup=result.backup||{};
      $('message').textContent=`Verified Memory backup created · ${backup.backup_memory_count||0} memories · SHA-256 ${String(backup.sha256||'').slice(0,16)}…`;
      await refresh({quiet:true});
    }catch(error){$('message').textContent=`Memory backup failed: ${error.message}`;}
  };
  $('encode-submit').onclick=async()=>{
    const body={kind:$('encode-kind').value,subject:$('encode-subject').value.trim(),content:$('encode-content').value.trim(),tags:$('encode-tags').value.split(',').map(x=>x.trim()).filter(Boolean),importance:Number($('encode-importance').value),confidence:Number($('encode-confidence').value),person_ref:$('encode-person').value.trim()||null,session_ref:$('encode-session').value.trim()||null,source_kind:'operator-memory-ui'};
    if(!body.subject||!body.content){$('encode-result').textContent='Subject and content are required.';return;}
    $('encode-result').textContent='Encoding memory…';
    try{const result=await post('/api/memory/encode',body);$('encode-result').textContent=`Encoded ${result.memory.kind} memory ${result.memory.memory_id.slice(0,8)}…`;$('encode-subject').value='';$('encode-content').value='';await refresh({quiet:true});}catch(error){$('encode-result').textContent=`Encode failed: ${error.message}`;}
  };
  $('recall-submit').onclick=async()=>{
    const query=$('recall-query').value.trim(); if(!query){$('recall-result').innerHTML='<div class="notice">Enter a recall query.</div>';return;}
    $('recall-result').innerHTML='<div class="notice">Searching differentiated memory…</div>';
    try{
      const kinds=selectedRecallKinds();
      if(!kinds.length){
        $('recall-result').innerHTML='<div class="notice">Choose at least one memory category.</div>';
        return;
      }
      const result=await post('/api/memory/recall',{
        query,
        kinds,
        limit:Number($('recall-limit').value)||10
      });
      $('recall-result').innerHTML=result.items.length
        ?result.items.map(item=>memoryCard(item,{score:true})).join('')
        :`<div class="notice">No active memories matched. Retrieval confidence ${pct(result.retrieval_confidence)}.</div>`;
      bindMemoryCards($('recall-result'));
      await refresh({quiet:true});
    }catch(error){
      $('recall-result').innerHTML=`<div class="notice">Recall failed: ${esc(error.message)}</div>`;
    }
  };
  $('consolidate').onclick=async()=>{
    if(selected.size<2){$('message').textContent='Select at least two active memories to consolidate.';return;}
    $('message').textContent=`Consolidating ${selected.size} memories…`;
    try{const result=await post('/api/memory/consolidate',{memory_ids:[...selected]});selected.clear();$('message').textContent=`Created consolidated semantic memory ${result.memory.memory_id.slice(0,8)}… with ${result.source_count} preserved source links.`;await refresh({quiet:true});}catch(error){$('message').textContent=`Consolidation failed: ${error.message}`;}
  };
  $('clear-selection').onclick=()=>{selected.clear();renderRecent(state?.recent||[]);};
  $('decay').onclick=async()=>{ $('message').textContent='Applying bounded salience decay…'; try{const result=await post('/api/memory/decay',{factor:0.92});$('message').textContent=`Salience decay applied to ${result.changed} records. Content and importance were preserved.`;await refresh({quiet:true});}catch(error){$('message').textContent=`Decay failed: ${error.message}`;} };
  $('drawer-archive').onclick=async()=>{if(!drawerMemory)return;try{await post('/api/memory/archive',{memory_id:drawerMemory.memory_id});closeDrawer();$('message').textContent='Memory softly archived; content remains stored and inspectable.';await refresh({quiet:true});}catch(error){$('message').textContent=`Archive failed: ${error.message}`;}};
  $('drawer-close').onclick=closeDrawer; $('drawer-backdrop').onclick=closeDrawer; document.addEventListener('keydown',e=>{if(e.key==='Escape')closeDrawer();});

  refresh();
})();
