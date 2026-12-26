(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({
    '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
  }[c]));

  const WIDTH=1500,HEIGHT=850,NODE_W=210,NODE_H=68;
  const LAYOUT_KEY='msc.fabric.ingest-lineage.layout.v1';
  let data=null;
  let positions=new Map();
  let view={x:0,y:0,scale:1};
  let pointer=null;
  let suppressedNodeClick=null;
  let selected=null;
  let loaded=false;
  let kind='all';
  let search='';

  async function req(url){
    const response=await fetch(url,{cache:'no-store'});
    let payload={};
    try{payload=await response.json()}catch(_){}
    if(!response.ok)throw new Error(payload.detail||payload.error||`${response.status} ${response.statusText}`);
    return payload;
  }

  function loadLayout(){
    // Layout is a local display preference, not graph data. Keep good
    // entries even if a different entry is damaged; absent positions are
    // assigned by the ordinary automatic layout.
    const restored=new Map();
    const coordinate=value=>Number.isFinite(value)&&Math.abs(value)<=1e6;
    try{
      const raw=JSON.parse(localStorage.getItem(LAYOUT_KEY)||'{}');
      if(raw&&typeof raw==='object'&&!Array.isArray(raw)){
        for(const [id,p] of Object.entries(raw)){
          if(!id.trim()||!p||typeof p!=='object'||Array.isArray(p))continue;
          if(!coordinate(p.x)||!coordinate(p.y))continue;
          restored.set(id,{x:p.x,y:p.y});
        }
      }
    }catch(_){}
    positions=restored;
  }
  function saveLayout(){
    try{localStorage.setItem(LAYOUT_KEY,JSON.stringify(Object.fromEntries(positions)))}catch(_){}
  }

  function visibleNodes(){
    if(!data)return[];
    const q=search.trim().toLowerCase();
    return (data.nodes||[]).filter(node=>{
      if(kind!=='all' && node.kind!==kind)return false;
      if(!q)return true;
      const haystack=[
        node.id,node.kind,node.title,node.status,
        JSON.stringify(node.detail||{})
      ].join(' ').toLowerCase();
      return haystack.includes(q);
    });
  }

  const columnFor=node=>({
    ingest_job:0,
    source_container:0,
    source_content:0,
    source_occurrence:1,
    immutable_archive:2,
    artifact:2,
    artifact_reference:2,
    evidence_anchor:3,
    source_tier_assignment:3,
    native_projection:4,
    learning_candidate:5,
    identity_mention:5,
    system_candidate:5,
    memory_record:6
  }[node.kind] ?? 6);

  function ensurePositions(){
    if(!data)return;
    const grouped=new Map();
    for(const node of data.nodes||[]){
      const col=columnFor(node);
      if(!grouped.has(col))grouped.set(col,[]);
      grouped.get(col).push(node);
    }
    for(const [col,nodes] of grouped){
      nodes.sort((a,b)=>String(a.title).localeCompare(String(b.title)));
      nodes.forEach((node,index)=>{
        if(positions.has(node.id))return;
        const rowGap=Math.max(92,Math.min(132,720/Math.max(1,nodes.length)));
        positions.set(node.id,{
          x:70+col*330,
          y:55+index*rowGap
        });
      });
    }
  }

  function applyTransform(){
    const world=$('lineage-world');
    if(world)world.setAttribute('transform',`translate(${view.x} ${view.y}) scale(${view.scale})`);
    if($('lineage-zoom'))$('lineage-zoom').textContent=`${Math.round(view.scale*100)}%`;
  }

  function nodeTone(status){
    const s=String(status||'').toLowerCase();
    if(/fail|blocked|quarantine|rejected|error/.test(s))return' failed';
    if(/pending|review|unresolved|raw_reference|attention|waiting/.test(s))return' attention';
    return'';
  }

  function render(){
    const nodeRoot=$('lineage-node-layer'),edgeRoot=$('lineage-edge-layer');
    if(!nodeRoot||!edgeRoot)return;
    ensurePositions();
    const nodes=visibleNodes();
    const ids=new Set(nodes.map(node=>node.id));
    const edges=(data?.edges||[]).filter(edge=>ids.has(edge.source)&&ids.has(edge.target));
    $('lineage-empty')?.classList.toggle('show',nodes.length===0);

    edgeRoot.innerHTML=edges.map(edge=>{
      const a=positions.get(edge.source),b=positions.get(edge.target);
      if(!a||!b)return'';
      return `<line class="lineage-edge ${esc(edge.kind)}" data-edge-id="${esc(edge.id)}" x1="${a.x+NODE_W/2}" y1="${a.y+NODE_H/2}" x2="${b.x+NODE_W/2}" y2="${b.y+NODE_H/2}" stroke-width="1.5"><title>${esc(edge.kind)}</title></line>`;
    }).join('');

    nodeRoot.innerHTML=nodes.map(node=>{
      const p=positions.get(node.id)||{x:0,y:0};
      const selectedClass=node.id===selected?' selected':'';
      const tone=nodeTone(node.status);
      const subtitle=`${node.kind.replaceAll('_',' ')} · ${node.status||'no status'}`;
      return `<g class="lineage-node${selectedClass}${tone}" data-node-id="${esc(node.id)}" transform="translate(${p.x} ${p.y})"><rect rx="11" width="${NODE_W}" height="${NODE_H}"></rect><text x="12" y="25">${esc(String(node.title||node.id).slice(0,31))}</text><text class="lineage-sub" x="12" y="47">${esc(subtitle.slice(0,43))}</text><title>${esc(node.title)} · ${esc(node.status)}</title></g>`;
    }).join('');
    bindNodes();
    applyTransform();
    renderInspector();
  }

  function renderMetrics(){
    const s=data?.summary||{};
    if($('lineage-jobs'))$('lineage-jobs').textContent=s.jobs??0;
    if($('lineage-artifacts'))$('lineage-artifacts').textContent=s.artifacts??0;
    if($('lineage-nodes'))$('lineage-nodes').textContent=s.nodes??0;
    if($('lineage-edges'))$('lineage-edges').textContent=s.edges??0;
  }

  function linkFor(node){
    if(!node)return null;
    if([
      'ingest_job','artifact','artifact_reference','source_container',
      'source_content','source_occurrence','immutable_archive','evidence_anchor',
      'source_tier_assignment'
    ].includes(node.kind))return'/master/ingest';
    if(node.kind==='identity_mention')return'/master/people';
    if(node.kind==='learning_candidate')return'/master/learning';
    if(node.kind==='system_candidate')return'/master/learning';
    if(node.kind==='native_projection')return'/master/ingest';
    if(node.kind==='memory_record')return'/master/memory';
    return null;
  }

  function renderInspector(){
    const title=$('lineage-inspector-title'),body=$('lineage-inspector-body');
    if(!title||!body)return;
    const node=(data?.nodes||[]).find(item=>item.id===selected);
    if(!node){
      title.textContent='Nothing selected';
      body.innerHTML='<div class="notice">Click a lineage node to inspect its exact runtime state.</div>';
      return;
    }
    title.textContent=node.title||node.id;
    const detail=node.detail||{};
    const rows=[
      ['Kind',node.kind],
      ['Status',node.status||'—'],
      ['Graph ID',node.id],
      ...Object.entries(detail).map(([k,v])=>[
        k,
        typeof v==='string'?v:JSON.stringify(v)
      ])
    ];
    const link=linkFor(node);
    body.innerHTML=rows.map(([k,v])=>`<div class="item"><strong>${esc(k)}</strong><span class="${k==='Graph ID'?'mono':''}">${esc(String(v??'—').slice(0,1200))}</span></div>`).join('')+
      (link?`<div class="actions section"><a class="btn" href="${link}">Open source workspace →</a></div>`:'');
  }

  function bindNodes(){
    document.querySelectorAll('#lineage-node-layer [data-node-id]').forEach(group=>{
      group.addEventListener('pointerdown',event=>{
        event.stopPropagation();
        if(pointer||event.button!==0)return;
        suppressedNodeClick=null;
        const id=group.dataset.nodeId;
        const p=worldPoint(event);
        const current=positions.get(id)||{x:0,y:0};
        pointer={
          mode:'node',id,pointerId:event.pointerId,
          start:p,
          origin:{...current},
          moved:false
        };
        group.classList.add('dragging');
        group.setPointerCapture?.(event.pointerId);
      });
      group.addEventListener('click',event=>{
        event.stopPropagation();
        if(pointer?.moved)return;
        // A browser click may follow pointerup after the drag state was cleared.
        if(event.detail!==0&&suppressedNodeClick===group.dataset.nodeId){
          suppressedNodeClick=null;
          return;
        }
        selected=group.dataset.nodeId;
        render();
      });
    });
  }

  function svgPoint(event){
    const svg=$('lineage-graph');
    if(!svg||!svg.createSVGPoint)return{x:0,y:0};
    const point=svg.createSVGPoint();
    point.x=event.clientX;point.y=event.clientY;
    const matrix=svg.getScreenCTM();
    if(!matrix)return{x:0,y:0};
    const p=point.matrixTransform(matrix.inverse());
    return{x:p.x,y:p.y};
  }
  function worldPoint(event){
    const p=svgPoint(event);
    return{x:(p.x-view.x)/view.scale,y:(p.y-view.y)/view.scale};
  }

  function initInteractions(){
    const svg=$('lineage-graph');if(!svg)return;
    svg.addEventListener('pointerdown',event=>{
      if(pointer||event.button!==0||event.target.closest?.('[data-node-id]'))return;
      suppressedNodeClick=null;
      const p=svgPoint(event);
      pointer={mode:'pan',pointerId:event.pointerId,start:p,origin:{x:view.x,y:view.y},moved:false};
      svg.setPointerCapture?.(event.pointerId);
    });
    svg.addEventListener('pointermove',event=>{
      if(!pointer||event.pointerId!==pointer.pointerId)return;
      if(pointer.mode==='node'){
        const p=worldPoint(event);
        const dx=p.x-pointer.start.x,dy=p.y-pointer.start.y;
        if(Math.abs(dx)+Math.abs(dy)>2)pointer.moved=true;
        if(!pointer.moved)return;
        positions.set(pointer.id,{
          x:pointer.origin.x+dx,
          y:pointer.origin.y+dy
        });
        renderGeometry();
      }else if(pointer.mode==='pan'){
        const p=svgPoint(event);
        const dx=p.x-pointer.start.x,dy=p.y-pointer.start.y;
        if(Math.abs(dx)+Math.abs(dy)>2)pointer.moved=true;
        if(!pointer.moved)return;
        view.x=pointer.origin.x+dx;
        view.y=pointer.origin.y+dy;
        applyTransform();
      }
    });
    const finish=(event,cancelled=false)=>{
      if(!pointer||event.pointerId!==pointer.pointerId)return;
      const gesture=pointer;
      pointer=null;
      if(gesture.mode==='node'&&gesture.moved){
        suppressedNodeClick=gesture.id;
        if(cancelled){
          positions.set(gesture.id,gesture.origin);
          renderGeometry();
        }else saveLayout();
      }else if(gesture.mode==='pan'&&gesture.moved&&cancelled){
        view.x=gesture.origin.x;
        view.y=gesture.origin.y;
        applyTransform();
      }
      document.querySelectorAll('.lineage-node.dragging').forEach(x=>x.classList.remove('dragging'));
    };
    svg.addEventListener('pointerup',event=>finish(event));
    svg.addEventListener('pointercancel',event=>finish(event,true));
    svg.addEventListener('lostpointercapture',event=>finish(event,true));
    svg.addEventListener('wheel',event=>{
      event.preventDefault();
      const point=svgPoint(event);
      const before={
        x:(point.x-view.x)/view.scale,
        y:(point.y-view.y)/view.scale
      };
      const next=Math.max(.2,Math.min(2.5,view.scale*(event.deltaY<0?1.1:.9)));
      view.x=point.x-before.x*next;
      view.y=point.y-before.y*next;
      view.scale=next;
      applyTransform();
    },{passive:false});
  }

  function renderGeometry(){
    const visible=new Set(visibleNodes().map(node=>node.id));
    document.querySelectorAll('#lineage-node-layer [data-node-id]').forEach(group=>{
      const p=positions.get(group.dataset.nodeId);
      if(p)group.setAttribute('transform',`translate(${p.x} ${p.y})`);
    });
    document.querySelectorAll('#lineage-edge-layer [data-edge-id]').forEach(line=>{
      const edge=(data?.edges||[]).find(item=>item.id===line.dataset.edgeId);
      if(!edge||!visible.has(edge.source)||!visible.has(edge.target))return;
      const a=positions.get(edge.source),b=positions.get(edge.target);
      if(!a||!b)return;
      line.setAttribute('x1',a.x+NODE_W/2);line.setAttribute('y1',a.y+NODE_H/2);
      line.setAttribute('x2',b.x+NODE_W/2);line.setAttribute('y2',b.y+NODE_H/2);
    });
  }

  function fit(){
    const nodes=visibleNodes();if(!nodes.length)return;
    ensurePositions();
    const ps=nodes.map(node=>positions.get(node.id)).filter(Boolean);
    const minX=Math.min(...ps.map(p=>p.x)),minY=Math.min(...ps.map(p=>p.y));
    const maxX=Math.max(...ps.map(p=>p.x+NODE_W)),maxY=Math.max(...ps.map(p=>p.y+NODE_H));
    const pad=80,w=Math.max(1,maxX-minX),h=Math.max(1,maxY-minY);
    view.scale=Math.max(.2,Math.min(1.5,(WIDTH-pad*2)/w,(HEIGHT-pad*2)/h));
    view.x=WIDTH/2-(minX+w/2)*view.scale;
    view.y=HEIGHT/2-(minY+h/2)*view.scale;
    applyTransform();
  }

  function reset(){
    positions.clear();
    view={x:0,y:0,scale:1};
    ensurePositions();
    saveLayout();
    render();
    fit();
  }

  async function load(){
    const title=$('lineage-inspector-title');
    if(title)title.textContent='Loading lineage…';
    try{
      data=await req('/api/fabric/visualizer?mode=ingest&limit=35');
      loaded=true;
      renderMetrics();
      render();
      fit();
    }catch(error){
      data={nodes:[],edges:[],summary:{}};
      renderMetrics();
      render();
      if(title)title.textContent='Lineage unavailable';
      if($('lineage-inspector-body'))$('lineage-inspector-body').innerHTML=`<div class="notice bad">${esc(error.message)}</div>`;
    }
  }

  function setMode(mode){
    document.querySelectorAll('[data-visualizer-mode]').forEach(button=>{
      button.classList.toggle('active',button.dataset.visualizerMode===mode);
    });
    if($('fabric-topology-view'))$('fabric-topology-view').hidden=mode!=='fabric';
    if($('fabric-lineage-view'))$('fabric-lineage-view').hidden=mode!=='ingest';
    try{localStorage.setItem('msc.fabric.visualizer.mode',mode)}catch(_){}
    if(mode==='ingest'&&!loaded)load();
  }

  loadLayout();
  initInteractions();
  document.querySelectorAll('[data-visualizer-mode]').forEach(button=>{
    button.onclick=()=>setMode(button.dataset.visualizerMode);
  });
  if($('lineage-refresh'))$('lineage-refresh').onclick=load;
  if($('lineage-fit'))$('lineage-fit').onclick=fit;
  if($('lineage-reset'))$('lineage-reset').onclick=reset;
  if($('lineage-search'))$('lineage-search').oninput=event=>{
    search=event.target.value;render();fit();
  };
  if($('lineage-kind'))$('lineage-kind').onchange=event=>{
    kind=event.target.value;render();fit();
  };
  let initial='fabric';
  try{initial=localStorage.getItem('msc.fabric.visualizer.mode')||'fabric'}catch(_){}
  if(!['fabric','ingest'].includes(initial))initial='fabric';
  setMode(initial);
})();
