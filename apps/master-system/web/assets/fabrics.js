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

  const GRAPH_WIDTH=1400,GRAPH_HEIGHT=800,NODE_WIDTH=168,NODE_HEIGHT=62;
  const GRAPH_LAYOUT_KEY='msc.fabric.layout.v1';
  let graphView={x:0,y:0,scale:1};
  let graphPositions=new Map();
  let graphPointer=null;

  function loadGraphLayout(){
    try{
      const raw=JSON.parse(localStorage.getItem(GRAPH_LAYOUT_KEY)||'{}');
      graphPositions=new Map(Object.entries(raw).map(([id,p])=>[id,{x:Number(p.x)||0,y:Number(p.y)||0}]));
    }catch(_){graphPositions=new Map()}
  }
  function saveGraphLayout(){
    try{localStorage.setItem(GRAPH_LAYOUT_KEY,JSON.stringify(Object.fromEntries(graphPositions)))}catch(_){}
  }
  function defaultGraphPosition(node,index,nodes){
    const ordered=[...nodes].sort((a,b)=>
      String(a.category).localeCompare(String(b.category)) ||
      String(a.title).localeCompare(String(b.title))
    );
    const i=Math.max(0,ordered.findIndex(x=>x.fabric_id===node.fabric_id));
    const cols=Math.max(4,Math.min(7,Math.ceil(Math.sqrt(Math.max(1,ordered.length)*1.35))));
    const rows=Math.max(1,Math.ceil(ordered.length/cols));
    const gapX=(GRAPH_WIDTH-120-NODE_WIDTH)/Math.max(1,cols-1);
    const gapY=(GRAPH_HEIGHT-110-NODE_HEIGHT)/Math.max(1,rows-1);
    return {
      x:60+(i%cols)*gapX,
      y:55+Math.floor(i/cols)*gapY
    };
  }
  function ensureGraphPositions(nodes){
    nodes.forEach((node,index)=>{
      if(!graphPositions.has(node.fabric_id))graphPositions.set(node.fabric_id,defaultGraphPosition(node,index,nodes));
    });
  }
  function applyGraphTransform(){
    const world=$('graph-world');if(!world)return;
    world.setAttribute('transform',`translate(${graphView.x} ${graphView.y}) scale(${graphView.scale})`);
    if($('graph-zoom'))$('graph-zoom').textContent=`${Math.round(graphView.scale*100)}%`;
  }
  function svgPoint(event){
    const svg=$('fabric-graph');
    if(!svg||!svg.createSVGPoint)return{x:0,y:0};
    const point=svg.createSVGPoint();point.x=event.clientX;point.y=event.clientY;
    const matrix=svg.getScreenCTM();if(!matrix)return{x:0,y:0};
    const p=point.matrixTransform(matrix.inverse());
    return{x:p.x,y:p.y};
  }
  function worldPoint(event){
    const p=svgPoint(event);
    return{x:(p.x-graphView.x)/graphView.scale,y:(p.y-graphView.y)/graphView.scale};
  }
  function updateGraphGeometry(){
    const visible=new Set(filteredNodes().map(x=>x.fabric_id));
    document.querySelectorAll('#graph-nodes [data-fabric]').forEach(group=>{
      const p=graphPositions.get(group.dataset.fabric);if(!p)return;
      group.setAttribute('transform',`translate(${p.x} ${p.y})`);
    });
    document.querySelectorAll('#graph-edges [data-source][data-target]').forEach(line=>{
      if(!visible.has(line.dataset.source)||!visible.has(line.dataset.target))return;
      const a=graphPositions.get(line.dataset.source),b=graphPositions.get(line.dataset.target);
      if(!a||!b)return;
      line.setAttribute('x1',a.x+NODE_WIDTH/2);line.setAttribute('y1',a.y+NODE_HEIGHT/2);
      line.setAttribute('x2',b.x+NODE_WIDTH/2);line.setAttribute('y2',b.y+NODE_HEIGHT/2);
    });
  }
  function renderGraph(){
    const nodes=filteredNodes();
    const visible=new Set(nodes.map(x=>x.fabric_id));
    ensureGraphPositions(state?.nodes||[]);
    const edges=(state?.edges||[]).filter(edge=>visible.has(edge.source)&&visible.has(edge.target));
    $('graph-empty')?.classList.toggle('show',nodes.length===0);
    const edgeRoot=$('graph-edges'),nodeRoot=$('graph-nodes');
    if(!edgeRoot||!nodeRoot)return;
    edgeRoot.innerHTML=edges.map(edge=>{
      const uses=Number(edge.uses||0),weight=Number(edge.weight||0);
      const a=nodeById(edge.source),b=nodeById(edge.target);
      const hot=Number(a?.activation||0)>=0.18||Number(b?.activation||0)>=0.18;
      const width=Math.min(5,1+weight*1.15+Math.log10(uses+1)*.45);
      return `<line class="fabric-graph-edge${hot?' hot':''}" data-source="${esc(edge.source)}" data-target="${esc(edge.target)}" stroke-width="${width.toFixed(2)}"><title>${esc(edge.source)} → ${esc(edge.target)} · ${esc(edge.kind)} · weight ${weight.toFixed(2)} · ${uses} uses</title></line>`;
    }).join('');
    nodeRoot.innerHTML=nodes.map(node=>{
      const activation=Number(node.activation||0),hot=activation>=0.18?' hot':'',sel=node.fabric_id===selected?' selected':'';
      return `<g class="fabric-graph-node${hot}${sel}" data-fabric="${esc(node.fabric_id)}" tabindex="0"><rect width="${NODE_WIDTH}" height="${NODE_HEIGHT}" rx="12"></rect><text x="12" y="23">${esc(node.title)}</text><text class="node-sub" x="12" y="42">${esc(node.category)} · ${esc(node.fabric_id)}</text><text class="node-activation" x="${NODE_WIDTH-12}" y="54" text-anchor="end">${pct(activation)}</text></g>`;
    }).join('');
    updateGraphGeometry();
    applyGraphTransform();
    nodeRoot.querySelectorAll('[data-fabric]').forEach(group=>{
      group.onpointerdown=e=>{
        e.stopPropagation();
        const id=group.dataset.fabric,p=worldPoint(e),pos=graphPositions.get(id)||{x:0,y:0};
        graphPointer={mode:'node',id,pointerId:e.pointerId,offsetX:p.x-pos.x,offsetY:p.y-pos.y,startX:p.x,startY:p.y,moved:false};
        group.classList.add('dragging');
        group.setPointerCapture?.(e.pointerId);
      };
      group.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();openDrawer(group.dataset.fabric)}};
    });
  }
  function fitGraph(){
    const nodes=filteredNodes();if(!nodes.length)return;
    ensureGraphPositions(state?.nodes||[]);
    const points=nodes.map(n=>graphPositions.get(n.fabric_id)).filter(Boolean);
    const minX=Math.min(...points.map(p=>p.x)),minY=Math.min(...points.map(p=>p.y));
    const maxX=Math.max(...points.map(p=>p.x+NODE_WIDTH)),maxY=Math.max(...points.map(p=>p.y+NODE_HEIGHT));
    const width=Math.max(1,maxX-minX),height=Math.max(1,maxY-minY),pad=70;
    const scale=Math.min(1.6,(GRAPH_WIDTH-pad*2)/width,(GRAPH_HEIGHT-pad*2)/height);
    graphView.scale=Math.max(.28,scale);
    graphView.x=(GRAPH_WIDTH-width*graphView.scale)/2-minX*graphView.scale;
    graphView.y=(GRAPH_HEIGHT-height*graphView.scale)/2-minY*graphView.scale;
    applyGraphTransform();
  }
  function resetGraphLayout(){
    graphPositions.clear();graphView={x:0,y:0,scale:1};ensureGraphPositions(state?.nodes||[]);saveGraphLayout();renderGraph();fitGraph();
  }
  function centerSelected(){
    if(!selected)return;
    const p=graphPositions.get(selected);if(!p)return;
    graphView.x=GRAPH_WIDTH/2-(p.x+NODE_WIDTH/2)*graphView.scale;
    graphView.y=GRAPH_HEIGHT/2-(p.y+NODE_HEIGHT/2)*graphView.scale;
    applyGraphTransform();
  }
  function initGraphInteractions(){
    loadGraphLayout();
    const svg=$('fabric-graph');if(!svg)return;
    svg.onpointerdown=e=>{
      if(e.target.closest?.('.fabric-graph-node'))return;
      const p=svgPoint(e);
      graphPointer={mode:'pan',pointerId:e.pointerId,startX:p.x,startY:p.y,viewX:graphView.x,viewY:graphView.y};
      svg.setPointerCapture?.(e.pointerId);
    };
    svg.onpointermove=e=>{
      if(!graphPointer||graphPointer.pointerId!==e.pointerId)return;
      if(graphPointer.mode==='node'){
        const p=worldPoint(e);
        const next={x:p.x-graphPointer.offsetX,y:p.y-graphPointer.offsetY};
        graphPointer.moved=graphPointer.moved||Math.hypot(p.x-graphPointer.startX,p.y-graphPointer.startY)>3;
        graphPositions.set(graphPointer.id,next);updateGraphGeometry();
      }else{
        const p=svgPoint(e);
        graphView.x=graphPointer.viewX+(p.x-graphPointer.startX);
        graphView.y=graphPointer.viewY+(p.y-graphPointer.startY);
        applyGraphTransform();
      }
    };
    const finish=e=>{
      if(!graphPointer||graphPointer.pointerId!==e.pointerId)return;
      const pointer=graphPointer;graphPointer=null;
      if(pointer.mode==='node'){
        document.querySelector(`#graph-nodes [data-fabric="${CSS.escape(pointer.id)}"]`)?.classList.remove('dragging');
        saveGraphLayout();
        if(!pointer.moved)openDrawer(pointer.id);
      }
    };
    svg.onpointerup=finish;svg.onpointercancel=finish;
    svg.onwheel=e=>{
      e.preventDefault();
      const p=svgPoint(e),before={x:(p.x-graphView.x)/graphView.scale,y:(p.y-graphView.y)/graphView.scale};
      const factor=e.deltaY<0?1.12:.89,newScale=Math.max(.24,Math.min(2.5,graphView.scale*factor));
      graphView.x=p.x-before.x*newScale;graphView.y=p.y-before.y*newScale;graphView.scale=newScale;applyGraphTransform();
    };
  }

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
      const kind=event.payload?.kind||'';
      const detail=event.event_type==='LEARN'?(event.payload?.subject||'memory encoded'):
        event.event_type==='REASON'?(event.payload?.goal||'reasoning pass'):
        event.event_type==='SIGNAL'&&kind==='native-ingest-job'
          ? `Ingested ${event.payload?.artifact_count||0} artifact(s) · ${event.payload?.source_project||event.payload?.source_name||'unscoped source'}`:
        event.event_type==='SIGNAL'&&kind==='identity-attribution'
          ? `Identity attribution · ${event.payload?.resolved_identity_people||0} resolved · ${event.payload?.unresolved_identity_mentions||0} unresolved`:
        event.event_type==='SIGNAL'&&kind==='learning-source-registration'
          ? `Learning projection · ${event.payload?.learning_registered||0} source(s) registered`:
        event.event_type==='SIGNAL'&&kind==='evidence-indexed'
          ? `Evidence indexed · ${event.payload?.memory_provenance_stored||0} provenance memories`:
        event.event_type==='SIGNAL'?`${event.source||'—'} → ${event.target||'—'} · ${kind||'signal'}`:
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
    renderMetrics(); renderNodes(); renderGraph(); renderConnections(); renderEvents();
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
    renderGraph();
    if(show){$('drawer').classList.add('open');$('drawer-backdrop').classList.add('open');$('drawer').setAttribute('aria-hidden','false');}
  }
  function closeDrawer(){selected=null;$('drawer').classList.remove('open');$('drawer-backdrop').classList.remove('open');$('drawer').setAttribute('aria-hidden','true');renderGraph();}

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

  document.querySelectorAll('#categories button').forEach(button=>button.onclick=()=>{document.querySelectorAll('#categories button').forEach(x=>x.classList.remove('active'));button.classList.add('active');category=button.dataset.category;renderNodes();renderGraph();fitGraph();});
  $('search').oninput=e=>{search=e.target.value;renderNodes();renderGraph();};
  $('refresh').onclick=()=>refresh(); $('learn-submit').onclick=learn; $('reason-submit').onclick=reason; $('pulse-submit').onclick=pulse; $('reset').onclick=resetActivation;
  $('graph-fit').onclick=fitGraph;$('graph-reset').onclick=resetGraphLayout;$('graph-center-selected').onclick=centerSelected;
  $('drawer-close').onclick=closeDrawer; $('drawer-backdrop').onclick=closeDrawer; document.addEventListener('keydown',e=>{if(e.key==='Escape')closeDrawer();});
  $('auto').onclick=()=>{if(autoTimer){clearInterval(autoTimer);autoTimer=null;$('auto').textContent='Auto: off';}else{autoTimer=setInterval(()=>refresh({quiet:true}),4000);$('auto').textContent='Auto: on';}};
  initGraphInteractions();
  refresh().then(()=>{ensureGraphPositions(state?.nodes||[]);renderGraph();fitGraph();});
})();
