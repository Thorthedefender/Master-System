(() => {
  const $ = id => document.getElementById(id);
  const esc = x => String(x ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const stamp = value => { if (!value) return '—'; const d = new Date(value); return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleString(); };
  const number = value => Number.isFinite(Number(value)) ? Number(value) : 0;
  const short = value => value ? String(value).slice(0, 12) : '—';
  async function req(url, options = {}) { const response = await fetch(url, {cache:'no-store', ...options}); let payload={}; try{payload=await response.json();}catch(_){} if(!response.ok) throw new Error(payload.detail||payload.error||`${response.status} ${response.statusText}`); return payload; }
  const post=(url,body={})=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  let autoTimer=null;
  let nodeModels={};
  let activeDrawerNode=null;

  function setNode(id,state,detail){ const root=$(id); if(!root)return; root.dataset.state=state; const badge=root.querySelector('[data-role="state"]'); const text=root.querySelector('[data-role="detail"]'); if(badge)badge.textContent=state.toUpperCase(); if(text)text.textContent=detail; }
  function metric(id,value,tone=''){ const root=$(id); if(!root)return; root.textContent=value; root.className=`value ${tone}`.trim(); }
  function activityItem(kind,title,detail,at,tone=''){ return `<div class="activity-item"><span class="activity-dot ${tone}"></span><div><strong>${esc(title)}</strong><span>${esc(detail)}</span><small>${esc(stamp(at))}</small></div><em>${esc(kind)}</em></div>`; }

  function ensureUpdatesNav(){
    const nav=document.querySelector('.mainnav');
    if(nav && !nav.querySelector('a[href="/master/updates"]')){
      const audit=nav.querySelector('a[href="/master/audit"]');
      const a=document.createElement('a'); a.href='/master/updates'; a.textContent='Updates';
      nav.insertBefore(a,audit||null);
    }
  }

  function ensureUpdateNode(){
    const topology=document.querySelector('.topology');
    if(!topology || $('node-updates')) return;
    const article=document.createElement('article');
    article.className='node'; article.id='node-updates'; article.dataset.state='offline'; article.dataset.nodeKey='updates';
    article.innerHTML='<div class="node-head"><div><span class="label">Lifecycle</span><h3>Update Center</h3></div><span class="node-state" data-role="state">OFFLINE</span></div><p data-role="detail">Waiting for updater telemetry…</p><div class="node-links"><a class="inspect" href="/master/updates">Open center →</a></div>';
    topology.appendChild(article);
  }

  function ensureDrawer(){
    if(document.querySelector('.msc-drawer')) return;
    document.body.insertAdjacentHTML('beforeend', `
      <div class="msc-drawer-backdrop" id="msc-drawer-backdrop"></div>
      <aside class="msc-drawer" id="msc-drawer" aria-hidden="true">
        <div class="msc-drawer-head"><div><div class="msc-drawer-kicker" id="drawer-kicker">Operational node</div><h2 id="drawer-title">Node</h2></div><button class="msc-drawer-close" id="drawer-close" aria-label="Close inspector">×</button></div>
        <div class="pill" id="drawer-state">UNKNOWN</div>
        <p class="msc-drawer-summary" id="drawer-summary">Select a node to inspect it.</p>
        <div class="msc-drawer-grid" id="drawer-grid"></div>
        <div class="list" id="drawer-details"></div>
        <div class="msc-drawer-actions" id="drawer-actions"></div>
      </aside>`);
    $('drawer-close').onclick=closeDrawer;
    $('msc-drawer-backdrop').onclick=closeDrawer;
    document.addEventListener('keydown',e=>{if(e.key==='Escape')closeDrawer();});
  }

  function closeDrawer(){
    activeDrawerNode=null;
    $('msc-drawer')?.classList.remove('open');
    $('msc-drawer-backdrop')?.classList.remove('open');
    $('msc-drawer')?.setAttribute('aria-hidden','true');
  }

  function openDrawer(key){
    const model=nodeModels[key]; if(!model)return;
    activeDrawerNode=key;
    $('drawer-kicker').textContent=model.kicker||'Operational node';
    $('drawer-title').textContent=model.title||key;
    $('drawer-state').textContent=String(model.state||'unknown').toUpperCase();
    $('drawer-state').className=`pill ${model.state==='online'||model.state==='current'?'good':(model.state==='offline'||model.state==='error'?'bad':'warn')}`;
    $('drawer-summary').textContent=model.summary||'No summary available.';
    $('drawer-grid').innerHTML=(model.metrics||[]).map(x=>`<div class="msc-mini"><span>${esc(x[0])}</span><b>${esc(x[1])}</b></div>`).join('');
    $('drawer-details').innerHTML=(model.details||[]).map(x=>`<div class="item"><strong>${esc(x[0])}</strong><span>${esc(x[1])}</span></div>`).join('');
    $('drawer-actions').innerHTML=(model.actions||[]).map(x=>`<a class="btn ${x.primary?'primary':''}" href="${esc(x.href)}">${esc(x.label)}</a>`).join('');
    $('msc-drawer').classList.add('open'); $('msc-drawer-backdrop').classList.add('open'); $('msc-drawer').setAttribute('aria-hidden','false');
  }

  function bindNodeCards(){
    document.querySelectorAll('.node').forEach(node=>{
      if(!node.dataset.nodeKey){
        const id=node.id.replace('node-',''); node.dataset.nodeKey=id;
      }
      node.style.cursor='pointer';
      node.tabIndex=0;
      node.onclick=e=>{ if(e.target.closest('a,button'))return; openDrawer(node.dataset.nodeKey); };
      node.onkeydown=e=>{ if((e.key==='Enter'||e.key===' ')&&!e.target.closest('a,button')){e.preventDefault();openDrawer(node.dataset.nodeKey);} };
    });
  }

  function renderActivity(masterDecisions,proposals,ingestEvents,deliveries,receipts,updates){
    const rows=[];
    for(const x of masterDecisions||[]) rows.push({kind:'decision',title:`${x.action||'decision'} · ${x.target||'Master'}`,detail:x.note||'Owner decision recorded',at:x.created_at,tone:'good'});
    for(const x of proposals||[]) rows.push({kind:'proposal',title:x.title||'Proposal',detail:x.summary||x.status||'Draft proposal',at:x.created_at,tone:'warn'});
    for(const x of ingestEvents||[]) rows.push({kind:'ingest',title:x.event_type||'Ingest event',detail:x.artifact_id||x.job_id||'ingest',at:x.created_at,tone:x.event_type==='SCANNER_ERROR'?'bad':''});
    for(const x of deliveries||[]) rows.push({kind:'delivery',title:`${x.status||'delivery'} · ${x.adapter_id||'adapter'}`,detail:x.receipt_id?`receipt ${x.receipt_id}`:(x.error||x.artifact_id||'handoff attempt'),at:x.finished_at||x.created_at,tone:x.status==='DELIVERED'?'good':(x.status==='FAILED'?'bad':'warn')});
    for(const x of receipts||[]) rows.push({kind:'receipt',title:`Receipt · ${x.adapter_id||'sandbox'}`,detail:`${x.person_ref||'unassigned'} · ${x.route||x.artifact_id||'handoff'}`,at:x.received_at,tone:'good'});
    if(updates?.checker?.checked_at_utc) rows.push({kind:'update',title:`Updater · ${updates.status||'checked'}`,detail:updates.checker.detail||'CI-approved channel checked',at:updates.checker.checked_at_utc,tone:updates.status==='CURRENT'?'good':(updates.status==='ERROR'?'bad':'warn')});
    rows.sort((a,b)=>String(b.at||'').localeCompare(String(a.at||'')));
    $('activity').innerHTML=rows.length?rows.slice(0,18).map(x=>activityItem(x.kind,x.title,x.detail,x.at,x.tone)).join(''):'<div class="notice">No recent activity is available yet.</div>';
    metric('event-count',rows.length);
  }

  function renderAttention(queue,ready,adapters,deliveries,people,updates){
    const items=[]; const review=number(queue?.artifacts_review_required); const quarantine=number(queue?.artifacts_quarantine); const approved=(ready||[]).length; const blocked=(adapters||[]).filter(x=>!x.configured).length; const failed=(deliveries||[]).filter(x=>x.status==='FAILED').length; const unassigned=number(people?.summary?.unassigned_artifacts);
    if(review)items.push(['Review required',`${review} staged artifact${review===1?'':'s'} need a decision.`,'/master/ingest','warn']);
    if(unassigned)items.push(['Unassigned people data',`${unassigned} artifact${unassigned===1?'':'s'} need person attribution.`,'/master/node?node=people','warn']);
    if(quarantine)items.push(['Quarantine',`${quarantine} artifact${quarantine===1?'':'s'} could not be routed safely.`,'/master/ingest','bad']);
    if(approved)items.push(['Ready for handoff',`${approved} approved artifact${approved===1?'':'s'} await downstream delivery.`,'/master/node?node=adapters','good']);
    if(blocked)items.push(['Adapters blocked',`${blocked} downstream adapter${blocked===1?'':'s'} are not configured.`,'/master/node?node=adapters','warn']);
    if(failed)items.push(['Delivery failures',`${failed} recorded handoff attempt${failed===1?'':'s'} failed.`,'/master/ingest','bad']);
    if(updates && updates.status==='UPDATE_AVAILABLE')items.push(['Runtime update available','The PC is behind the latest CI-approved deployment commit.','/master/updates','good']);
    if(updates && ['ERROR','DIVERGED','BLOCKED_DIRTY'].includes(updates.status))items.push(['Updater needs attention',updates.checker?.detail||updates.status,'/master/updates','bad']);
    $('attention').innerHTML=items.length?items.map(([title,text,href,tone])=>`<a class="attention-row ${tone}" href="${href}"><strong>${esc(title)}</strong><span>${esc(text)}</span><b>Open →</b></a>`).join(''):'<div class="notice">No current items require operator attention.</div>';
  }

  function renderAdapters(adapters){
    $('adapters').innerHTML=(adapters||[]).length?adapters.map(x=>`<a class="adapter-row" href="/master/node?node=adapter&adapter=${encodeURIComponent(x.adapter_id)}"><div><strong>${esc(x.title||x.adapter_id)}</strong><span>${esc((x.domains||[]).join(' · '))}</span></div><b class="${x.configured?'good':'warn'}">${x.configured?'READY':'BLOCKED'} →</b></a>`).join(''):'<div class="notice">No adapter status is available.</div>';
  }

  function buildNodeModels({master,health,ingest,adapters,ready,people,sandbox,receipts,updates,deliveries}){
    const queue=ingest?.queue||{}; const configured=adapters.filter(x=>x.configured).length; const healthState=health?.overall||health?.run?.status||master?.health?.status||'unknown';
    nodeModels={
      master:{kicker:'Core runtime',title:'Master Runtime',state:master?'online':'offline',summary:master?`MSC runtime is responding. Health is ${healthState}.`:'Master API is unavailable.',metrics:[['Health',healthState],['Routes',master?.route_count??'—'],['Safe mode',String(master?.safe_mode??'—')]],details:[['Version',master?.current_version||'runtime'],['Role','Primary Control Center runtime and owner surface.']],actions:[{label:'Open node',href:'/master/node?node=master',primary:true},{label:'Control',href:'/master/control'}]},
      ingest:{kicker:'Boundary',title:'Ingest Node',state:ingest?'online':'offline',summary:ingest?`${number(queue.jobs_total)} jobs are known; ${number(queue.artifacts_review_required)} need review.`:'Ingest API is unavailable.',metrics:[['Jobs',number(queue.jobs_total)],['Review',number(queue.artifacts_review_required)],['Quarantine',number(queue.artifacts_quarantine)]],details:[['Mode',ingest?.mode||'—'],['Boundary','Stages/classifies exports; does not open downstream SQLite stores.']],actions:[{label:'Open node',href:'/master/node?node=ingest',primary:true},{label:'Open queue',href:'/master/ingest'}]},
      people:{kicker:'Identity',title:'Person Routing',state:people?(number(people.summary?.review_required)?'degraded':'online'):'offline',summary:people?`${number(people.summary?.people_known)} people are represented in staged routing metadata.`:'Person routing metadata is unavailable.',metrics:[['People',number(people?.summary?.people_known)],['Unassigned',number(people?.summary?.unassigned_artifacts)],['Review',number(people?.summary?.review_required)]],details:[['Purpose','Tracks effective person attribution and routing without bypassing review.']],actions:[{label:'Open node',href:'/master/node?node=people',primary:true},{label:'People',href:'/master/people'}]},
      adapters:{kicker:'Handoff',title:'Destination Adapters',state:configured?'online':'blocked',summary:`${configured}/${adapters.length||5} downstream adapters are configured.`,metrics:[['Configured',`${configured}/${adapters.length||5}`],['Ready',ready.length],['Delivered',deliveries.filter(x=>x.status==='DELIVERED').length]],details:[['Boundary','Destination-specific API delivery with receipt/idempotency semantics.']],actions:[{label:'Open node',href:'/master/node?node=adapters',primary:true},{label:'Adapter queue',href:'/master/ingest'}]},
      sandbox:{kicker:'Receipt',title:'Handoff Lab',state:sandbox?'online':'offline',summary:sandbox?`${sandbox.receipts_total||0} delivery receipts are recorded in the non-authoritative sandbox.`:'Receipt sandbox is unavailable.',metrics:[['Receipts',sandbox?.receipts_total||0],['People seen',sandbox?.people_seen||0],['Recent',receipts.length]],details:[['Storage','Receipt metadata only; delivered file bytes are not exposed by this surface.']],actions:[{label:'Open node',href:'/master/node?node=sandbox',primary:true},{label:'Handoff Lab',href:'/master/handoff-lab'}]},
      connector:{kicker:'Edge',title:'Node Connector',state:'paused',summary:'Connector repair remains intentionally parked during this UI/update round.',metrics:[['State','PAUSED'],['Probes','OFF'],['Mutations','OFF']],details:[['Boundary','No connector repair, probing, volume mutation, or database changes are performed here.']],actions:[{label:'Open visual node',href:'/master/node?node=connector',primary:true}]},
      updates:{kicker:'Lifecycle',title:'Update Center',state:updates?.status==='CURRENT'?'current':(updates?.status==='ERROR'?'error':'degraded'),summary:updates?.state_connected?(updates.checker?.detail||`Update channel is ${updates.status}.`):'Update Center is online; Windows host telemetry is not connected yet.',metrics:[['State',updates?.status||'NOT CONNECTED'],['Local',short(updates?.runtime?.local_sha)],['Approved',short(updates?.runtime?.approved_sha)]],details:[['Channel',updates?.channel||'deploy-approved'],['Last check',stamp(updates?.runtime?.last_check)],['Safety','CI-approved target · health gate · rollback.']],actions:[{label:'Open Update Center',href:'/master/updates',primary:true}]}
    };
  }

  async function refresh({quiet=false}={}){
    if(!quiet)$('message').textContent='Refreshing dashboard…';
    const results=await Promise.allSettled([
      req('/api/master/status'),req('/api/master/health'),req('/api/master/decisions'),req('/api/master/proposals'),
      req('/api/ingest/summary'),req('/api/ingest/adapters'),req('/api/ingest/ready?limit=100'),req('/api/ingest/events'),req('/api/ingest/deliveries?limit=100'),
      req('/api/ingest/people?limit=5000'),req('/api/sandbox/summary'),req('/api/sandbox/receipts?limit=100'),req('/api/update/status')
    ]);
    const val=i=>results[i].status==='fulfilled'?results[i].value:null;
    const master=val(0),health=val(1),decisions=val(2)?.items||[],proposals=val(3)?.items||[],ingest=val(4),adapters=val(5)?.adapters||[],ready=val(6)?.envelopes||[],events=val(7)?.events||[],deliveries=val(8)?.deliveries||[],people=val(9),sandbox=val(10),receipts=val(11)?.receipts||[],updates=val(12);
    const queue=ingest?.queue||{}; const masterOnline=Boolean(master), ingestOnline=Boolean(ingest), peopleOnline=Boolean(people), sandboxOnline=Boolean(sandbox); const healthState=health?.overall||health?.run?.status||master?.health?.status||'unknown'; const configured=adapters.filter(x=>x.configured).length; const delivered=deliveries.filter(x=>x.status==='DELIVERED').length;
    metric('system-state',masterOnline&&ingestOnline?'ONLINE':masterOnline?'DEGRADED':'OFFLINE',masterOnline&&ingestOnline?'ok':'warn');
    metric('review-count',number(queue.artifacts_review_required),number(queue.artifacts_review_required)?'warn':'ok'); metric('ready-count',ready.length,ready.length?'warn':'ok'); metric('adapter-count',`${configured}/${adapters.length||5}`,configured?'ok':'warn'); metric('receipt-count',sandbox?.receipts_total??delivered,(sandbox?.receipts_total||delivered)?'ok':'');
    setNode('node-master',masterOnline?'online':'offline',masterOnline?`${master.current_version||'runtime'} · health ${healthState}`:'Master API unavailable');
    setNode('node-ingest',ingestOnline?'online':'offline',ingestOnline?`${number(queue.jobs_total)} jobs · ${number(queue.artifacts_review_required)} review`:'Ingest API unavailable');
    setNode('node-people',peopleOnline?(number(people.summary?.review_required)?'degraded':'online'):'offline',peopleOnline?`${number(people.summary?.people_known)} people · ${number(people.summary?.unassigned_artifacts)} unassigned`:'Routing metadata unavailable');
    setNode('node-adapters',configured?'online':'blocked',`${configured}/${adapters.length||5} configured · ${ready.length} ready`);
    setNode('node-sandbox',sandboxOnline?'online':'offline',sandboxOnline?`${sandbox.receipts_total||0} receipts · ${sandbox.people_seen||0} people seen`:'Receipt sandbox unavailable');
    setNode('node-connector','paused','Connector intentionally parked for this build');
    setNode('node-updates',updates?.status==='CURRENT'?'online':(updates?.status==='ERROR'?'offline':'degraded'),updates?.state_connected?`${updates.status} · approved ${short(updates.runtime?.approved_sha)}`:'Host updater telemetry not connected yet');
    $('runtime-note').textContent=masterOnline?`Master ${master.current_version||'runtime'} · ${master.route_count??'—'} routes · safe mode ${String(master.safe_mode)}`:'Master runtime status is unavailable.';
    $('ingest-note').textContent=ingestOnline?`Ingest ${ingest.mode||'STAGE_ONLY'} · ${number(queue.jobs_total)} jobs · ${number(queue.artifacts_quarantine)} quarantine`:'Ingest is unavailable; its dedicated UI can still fall back to fixture mode.';
    renderAdapters(adapters); renderAttention(queue,ready,adapters,deliveries,people,updates); renderActivity(decisions,proposals,events,deliveries,receipts,updates);
    buildNodeModels({master,health,ingest,adapters,ready,people,sandbox,receipts,updates,deliveries});
    if(activeDrawerNode)openDrawer(activeDrawerNode);
    $('last-refresh').textContent=new Date().toLocaleTimeString(); $('overall').textContent=masterOnline&&ingestOnline?'ONLINE · LIVE':masterOnline?'DEGRADED':'OFFLINE'; $('overall').dataset.state=masterOnline&&ingestOnline?'online':'degraded'; $('overall').className=`pill status-pill ${masterOnline&&ingestOnline?'good':'warn'}`;
    if(!quiet)$('message').textContent=masterOnline&&ingestOnline?'Dashboard is live. Click any topology card itself to open its interactive operator drawer; use the links for full-page drill-down.':masterOnline?'Master is online; one or more integrated services are unavailable.':'Master runtime is unavailable.';
  }
  async function runHealth(){ $('message').textContent='Running Master health check…'; try{const x=await post('/api/master/health',{}); $('message').textContent=`Master health: ${x.overall||x.run?.status||'complete'}.`; await refresh({quiet:true});}catch(e){$('message').textContent=`Health check failed: ${e.message}`;} }
  async function scanIngest(){ $('message').textContent='Scanning ingest drop…'; try{const x=await post('/api/ingest/scan',{}); $('message').textContent=`Ingest scan complete · ${(x.processed||[]).length} processed · ${(x.errors||[]).length} errors.`; await refresh({quiet:true});}catch(e){$('message').textContent=`Ingest scan unavailable: ${e.message}`;} }
  function toggleAuto(){ if(autoTimer){clearInterval(autoTimer);autoTimer=null;$('auto').textContent='Auto refresh: off';return;} autoTimer=setInterval(()=>refresh({quiet:true}).catch(()=>{}),15000); $('auto').textContent='Auto refresh: 15s'; }

  ensureUpdatesNav(); ensureUpdateNode(); ensureDrawer(); bindNodeCards();
  $('refresh').onclick=()=>refresh().catch(e=>$('message').textContent=`Refresh failed: ${e.message}`); $('health').onclick=runHealth; $('scan').onclick=scanIngest; $('auto').onclick=toggleAuto;
  refresh().catch(e=>$('message').textContent=`Initial load failed: ${e.message}`);
})();
