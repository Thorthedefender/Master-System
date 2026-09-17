(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const pct = value => `${Math.round(Number(value || 0) * 100)}%`;
  const stamp = value => { if(!value) return '—'; const d=new Date(value); return Number.isNaN(d.getTime())?String(value):d.toLocaleString(); };
  async function req(url, options={}) { const response=await fetch(url,{cache:'no-store',...options}); let payload={}; try{payload=await response.json();}catch(_){} if(!response.ok) throw new Error(payload.detail||payload.error||`${response.status} ${response.statusText}`); return payload; }
  const post=(url,body={})=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});

  let state=null;
  let category='all';
  let search='';
  let selected=null;
  let autoTimer=setInterval(()=>refresh({quiet:true}),4000);

  function setMessage(text,tone='') { const el=$('message'); el.textContent=text; el.className=`notice ${tone}`.trim(); }
  function setStatus(text,tone='good') { const el=$('fabric-status'); el.textContent=text; el.className=`pill ${tone}`; }
  function metric(id,value,tone='') { const el=$(id); el.textContent=value; el.className=`value ${tone}`.trim(); }

  function filteredNodes(){
    if(!state) return [];
    const q=search.trim().toLowerCase();
    return state.nodes.filter(node => {
      if(category!=='all' && node.category!==category) return false;
      if(q && !`${node.title} ${node.fabric_id} ${node.role} ${node.category}`.toLowerCase().includes(q)) return false;
      return true;
    });
  }

  function renderNodes(){
    const nodes=filteredNodes();
    $('fabric-map').innerHTML=nodes.length?nodes.map(node=>{
      const activation=Number(node.activation||0);
      const hot=activation>=0.18?' hot':'';
      return `<article class="fabric-node${hot}" data-fabric="${esc(node.fabric_id)}" tabindex="0"><div class="fabric-head"><div><div class="fabric-cat">${esc(node.category)}</div><h3>${esc(node.title)}</h3></div><span class="activation">${pct(activation)}</span></div><p>${esc(node.role)}</p><div class="degree"><span>IN <b>${esc(node.in_degree)}</b></span><span>OUT <b>${esc(node.out_degree)}</b></span><span>ID <b>${esc(node.fabric_id)}</b></span></div><div class="heat"><i style="width:${Math.max(2,activation*100)}%"></i></div></article>`;
    }).join(''):'<div class="notice">No fabrics match the current filter.</div>';
    document.querySelectorAll('.fabric-node').forEach(node=>{
      node.onclick=()=>openDrawer(node.dataset.fabric);
      node.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();openDrawer(node.dataset.fabric);}};
    });
  }

  function renderConnections(){
    const edges=[...(state?.edges||[])].sort((a,b)=>(Number(b.weight)-Number(a.weight))||(Number(b.uses)-Number(a.uses))).slice(0,18);
    $('connections').innerHTML=edges.length?edges.map(edge=>`<div class="connection"><strong>${esc(edge.source)} → ${esc(edge.target)}</strong><span>${esc(edge.kind)} · ${esc(edge.uses)} uses</span><b>${Number(edge.weight).toFixed(2)}</b></div>`).join(''):'<div class="notice">No pathways are available.</div>';
  }

  function renderEvents(){
    const events=state?.events||[];
    $('events').innerHTML=events.length?events.slice(0,24).map(event=>{
      const detail=event.event_type==='LEARN'?(event.payload?.subject||'memory encoded'):
        event.event_type==='REASON'?(event.payload?.goal||'reasoning pass'):
        event.event_type==='SIGNAL'?`${event.source||'—'} → ${event.target||'—'} · ${event.payload?.kind||'signal'}`:
        `${event.source||'—'} → ${event.target||'—'}`;
      return `<div class="event"><i></i><div><strong>${esc(detail)}</strong><span>strength ${Number(event.strength||0).toFixed(2)}</span><small>${esc(stamp(event.created_at))}</small></div><em>${esc(event.event_type)}</em></div>`;
    }).join(''):'<div class="notice">No fabric events yet. Teach, reason, or fire a signal to create one.</div>';
  }

  function renderMetrics(){
    const t=state?.totals||{};
    metric('metric-fabrics',t.fabrics??0,'ok');
    metric('metric-active',t.active_fabrics??0,(t.active_fabrics||0)?'ok':'');
    metric('metric-connections',t.connections??0);
    metric('metric-memories',t.memories??0,(t.memories||0)?'ok':'');
    metric('metric-reasoning',t.reasoning_runs??0);
    metric('metric-events',t.events??0);
  }

  function render(){
    renderMetrics(); renderNodes(); renderConnections(); renderEvents();
    $('last-refresh').textContent=new Date().toLocaleTimeString();
    if(selected) openDrawer(selected,false);
  }

  async function refresh({quiet=false}={}){
    try{
      if(!quiet)setMessage('Refreshing cognitive fabric…');
      state=await req('/api/fabric/state?event_limit=60&memory_limit=40');
      render(); setStatus('ONLINE','good');
      if(!quiet)setMessage(`Fabric online · ${state.totals.fabrics} nodes · ${state.totals.connections} pathways · ${state.totals.memories} memories.`,'good');
    }catch(error){
      setStatus('OFFLINE','bad'); setMessage(`Cognitive fabric unavailable: ${error.message}`,'bad');
    }
  }

  function nodeById(id){return state?.nodes?.find(x=>x.fabric_id===id)||null;}
  function edgesFor(id){return (state?.edges||[]).filter(x=>x.source===id||x.target===id).sort((a,b)=>Number(b.weight)-Number(a.weight));}

  function openDrawer(id,show=true){
    const node=nodeById(id); if(!node)return; selected=id;
    $('drawer-category').textContent=node.category.toUpperCase(); $('drawer-title').textContent=node.title; $('drawer-role').textContent=node.role;
    $('drawer-activation').textContent=pct(node.activation); $('drawer-in').textContent=node.in_degree; $('drawer-out').textContent=node.out_degree;
    const edges=edgesFor(id);
    $('drawer-connections').innerHTML=edges.length?edges.map(edge=>{
      const outgoing=edge.source===id;
      return `<div class="connection"><strong>${outgoing?'→':'←'} ${esc(outgoing?edge.target:edge.source)}</strong><span>${esc(edge.kind)} · ${esc(edge.uses)} uses</span><b>${Number(edge.weight).toFixed(2)}</b></div>`;
    }).join(''):'<div class="notice">No connected pathways.</div>';
    $('pulse-target').innerHTML=(state.nodes||[]).filter(x=>x.fabric_id!==id).map(x=>`<option value="${esc(x.fabric_id)}">${esc(x.title)}</option>`).join('');
    if(show){$('drawer').classList.add('open');$('drawer-backdrop').classList.add('open');$('drawer').setAttribute('aria-hidden','false');}
  }
  function closeDrawer(){selected=null;$('drawer').classList.remove('open');$('drawer-backdrop').classList.remove('open');$('drawer').setAttribute('aria-hidden','true');}

  async function learn(){
    const subject=$('learn-subject').value.trim(),content=$('learn-content').value.trim(),tags=$('learn-tags').value.split(',').map(x=>x.trim()).filter(Boolean),importance=Number($('learn-importance').value);
    if(!subject||!content){$('learn-result').textContent='Subject and knowledge are both required.';return;}
    $('learn-submit').disabled=true;$('learn-result').textContent='Encoding memory and activating learning pathways…';
    try{
      const result=await post('/api/fabric/learn',{subject,content,tags,importance});
      const m=result.memory;$('learn-result').innerHTML=`<strong>Learned: ${esc(m.subject)}</strong><br>memory ${esc(m.memory_id.slice(0,12))} · importance ${Number(m.importance).toFixed(2)} · ${esc(m.tags.join(' · ')||'no tags')}`;
      $('learn-content').value=''; await refresh({quiet:true});
    }catch(error){$('learn-result').textContent=`Learning failed: ${error.message}`;}finally{$('learn-submit').disabled=false;}
  }

  async function reason(){
    const goal=$('reason-goal').value.trim(),premises=$('reason-premises').value.split('\n').map(x=>x.trim()).filter(Boolean);
    if(!goal){$('reason-result').textContent='A goal or question is required.';return;}
    $('reason-submit').disabled=true;$('reason-result').textContent='Loading context and running Logic Fabric association pass…';
    try{
      const result=await post('/api/fabric/reason',{goal,premises,limit:8}),r=result.reasoning;
      const steps=(r.steps||[]).map((step,i)=>`<div class="reason-step"><b>${i+1}</b><span>${esc(step)}</span></div>`).join('');
      const assoc=(r.associations||[]).map(x=>`<div class="assoc"><strong>${esc(x.subject)}</strong><span>score ${Number(x.score).toFixed(3)} · overlap ${esc(x.overlap)} · importance ${Number(x.importance).toFixed(2)}</span><span>${esc(String(x.content).slice(0,220))}</span></div>`).join('');
      $('reason-result').innerHTML=`<strong>Confidence ${Math.round(Number(r.confidence||0)*100)}%</strong>${steps}${assoc||'<div class="assoc"><span>No stored memory matched strongly enough yet.</span></div>'}`;
      await refresh({quiet:true});
    }catch(error){$('reason-result').textContent=`Reasoning failed: ${error.message}`;}finally{$('reason-submit').disabled=false;}
  }

  async function pulse(){
    if(!selected)return;
    const target=$('pulse-target').value,kind=$('pulse-kind').value.trim()||'operator-signal',strength=Number($('pulse-strength').value);
    $('pulse-submit').disabled=true;
    try{await post('/api/fabric/pulse',{source:selected,target,kind,strength});await refresh({quiet:true});openDrawer(selected,false);setMessage(`Signal fired: ${selected} → ${target}.`,'good');}catch(error){setMessage(`Signal failed: ${error.message}`,'bad');}finally{$('pulse-submit').disabled=false;}
  }

  async function resetActivation(){
    try{await post('/api/fabric/reset-activation',{});await refresh({quiet:true});setMessage('Activation cleared. Durable memories and learned edge weights were preserved.','good');}catch(error){setMessage(`Reset failed: ${error.message}`,'bad');}
  }

  document.querySelectorAll('#categories button').forEach(button=>button.onclick=()=>{document.querySelectorAll('#categories button').forEach(x=>x.classList.remove('active'));button.classList.add('active');category=button.dataset.category;renderNodes();});
  $('search').oninput=e=>{search=e.target.value;renderNodes();};
  $('refresh').onclick=()=>refresh(); $('learn-submit').onclick=learn; $('reason-submit').onclick=reason; $('pulse-submit').onclick=pulse; $('reset').onclick=resetActivation;
  $('drawer-close').onclick=closeDrawer; $('drawer-backdrop').onclick=closeDrawer; document.addEventListener('keydown',e=>{if(e.key==='Escape')closeDrawer();});
  $('auto').onclick=()=>{if(autoTimer){clearInterval(autoTimer);autoTimer=null;$('auto').textContent='Auto: off';}else{autoTimer=setInterval(()=>refresh({quiet:true}),4000);$('auto').textContent='Auto: on';}};
  refresh();
})();
