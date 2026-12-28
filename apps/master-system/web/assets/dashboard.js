(() => {
  const $ = id => document.getElementById(id);
  const esc = x => String(x ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const stamp = value => { if(!value)return '—'; const d=new Date(value); return Number.isNaN(d.getTime())?String(value):d.toLocaleString(); };
  const count = value => Number.isSafeInteger(value)&&value>=0?value:null;
  const number = value => count(value)??'unknown';
  const percentage = value => typeof value==='number'&&Number.isFinite(value)&&value>=0&&value<=1?
    Math.round(value*100)+'%':'unknown';
  const pendingState = value => count(value)===null?'review-unknown':count(value)>0?'review':'online';
  const nodeStateLabel = (state,key='')=>({online:'RESPONDING',responding:'RESPONDING',offline:'UNAVAILABLE',review:'REVIEW NEEDED','review-unknown':'REVIEW UNKNOWN',unknown:'UNKNOWN',degraded:key==='updates'?'RECORD ONLY':'UNKNOWN',error:'REPORTED ERROR',blocked:'BLOCKED',stale:'STALE RESPONSE'})[state]||String(state||'unknown').toUpperCase();
  const list = value => Array.isArray(value)&&value.every(x=>x&&typeof x==='object'&&!Array.isArray(x))?value:null;
  const listCount = value => Array.isArray(value)?value.length:'unknown';
  const adapterSummary = adapters => Array.isArray(adapters)&&adapters.every(x=>typeof x.configured==='boolean')?
    {configured:adapters.filter(x=>x.configured).length,total:adapters.length}:null;
  const deliveryCount = deliveries => Array.isArray(deliveries)&&deliveries.every(x=>typeof x.status==='string')?
    deliveries.filter(x=>x.status==='DELIVERED').length:'unknown';
  const sourceValue = result => result?.status==='fulfilled'&&result.value&&typeof result.value==='object'&&
    !Array.isArray(result.value)&&Object.keys(result.value).length>0&&(!Object.hasOwn(result.value,'ok')||result.value.ok===true)?result.value:null;
  const short = value => value ? String(value).slice(0,12) : '—';
  async function req(url,options={}){const r=await fetch(url,{cache:'no-store',...options});let p={};try{p=await r.json();}catch(_){if(!options.method||options.method==='GET')throw Error('Invalid response');}if(!r.ok)throw new Error(p.detail||p.error||`${r.status} ${r.statusText}`);return p;}
  const post=(url,body={})=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  let autoTimer=null,nodeModels={},activeDrawerNode=null,refreshEpoch=0,topologySample=null,topologyReceived=0,sourceEvidenceSnapshot=null,reviewOverviewSnapshot=null,deploymentOverviewSnapshot=null,refreshOutstanding=0,topologyOutstanding=0;

  const observedRevision=value=>typeof value==='string'&&/^[0-9a-f]{40}$/.test(value)?value:'unknown';
  const observedCheckerState=value=>['CURRENT','UPDATE_AVAILABLE','ERROR','DIVERGED','BLOCKED_DIRTY'].includes(value)?value:'unknown';
  function setNode(id,state,detail){const root=$(id);if(!root)return;if(state==='online')state='responding';root.dataset.state=state;const badge=root.querySelector('[data-role="state"]'),text=root.querySelector('[data-role="detail"]');if(badge)badge.textContent=nodeStateLabel(state,id.replace('node-',''));if(text)text.textContent=detail;}
  function metric(id,value,tone=''){const root=$(id);if(!root)return;root.textContent=value;root.className=`value ${tone}`.trim();}
  function activityItem(kind,title,detail,at,tone=''){return `<div class="activity-item"><span class="activity-dot ${tone}"></span><div><strong>${esc(title)}</strong><span>${esc(detail)}</span><small>${esc(stamp(at))}</small></div><em>${esc(kind)}</em></div>`;}

  function ensureUpdatesNav(){const nav=document.querySelector('.mainnav');if(!nav)return;if(!nav.querySelector('a[href="/master/learning"]')){const ingest=nav.querySelector('a[href="/master/ingest"]'),a=document.createElement('a');a.href='/master/learning';a.textContent='Learning';nav.insertBefore(a,ingest||null);}if(!nav.querySelector('a[href="/master/updates"]')){const audit=nav.querySelector('a[href="/master/audit"]'),a=document.createElement('a');a.href='/master/updates';a.textContent='Updates';nav.insertBefore(a,audit||null);}}
  function ensureUpdateNode(){const topology=document.querySelector('.topology');if(!topology||$('node-updates'))return;const article=document.createElement('article');article.className='node';article.id='node-updates';article.dataset.state='offline';article.dataset.nodeKey='updates';article.innerHTML='<div class="node-head"><div><span class="label">Lifecycle</span><h3>Update Center</h3></div><span class="node-state" data-role="state">OFFLINE</span></div><p data-role="detail">Waiting for updater telemetry…</p><div class="node-links"><a class="inspect" href="/master/updates">Open center →</a></div>';topology.appendChild(article);}
  function ensureDrawer(){if(document.querySelector('.msc-drawer'))return;document.body.insertAdjacentHTML('beforeend',`<div class="msc-drawer-backdrop" id="msc-drawer-backdrop"></div><aside class="msc-drawer" id="msc-drawer" aria-hidden="true"><div class="msc-drawer-head"><div><div class="msc-drawer-kicker" id="drawer-kicker">Operational node</div><h2 id="drawer-title">Node</h2></div><button class="msc-drawer-close" id="drawer-close" aria-label="Close inspector">×</button></div><div class="pill" id="drawer-state">UNKNOWN</div><p class="msc-drawer-summary" id="drawer-summary">Select a node to inspect it.</p><div class="msc-drawer-grid" id="drawer-grid"></div><div class="list" id="drawer-details"></div><div class="msc-drawer-actions" id="drawer-actions"></div></aside>`);$('drawer-close').onclick=closeDrawer;$('msc-drawer-backdrop').onclick=closeDrawer;document.addEventListener('keydown',e=>{if(e.key==='Escape')closeDrawer();});}
  function closeDrawer(){activeDrawerNode=null;$('msc-drawer')?.classList.remove('open');$('msc-drawer-backdrop')?.classList.remove('open');$('msc-drawer')?.setAttribute('aria-hidden','true');}
  function openDrawer(key){const model=nodeModels[key];if(!model)return;activeDrawerNode=key;$('drawer-kicker').textContent=model.kicker||'Operational node';$('drawer-title').textContent=model.title||key;$('drawer-state').textContent=nodeStateLabel(model.state,key);$('drawer-state').className=`pill ${['current'].includes(model.state)?'good':(model.state==='error'?'bad':(['review','blocked','review-unknown'].includes(model.state)?'warn':''))}`;$('drawer-summary').textContent=model.summary||'No summary available.';$('drawer-grid').innerHTML=(model.metrics||[]).map(x=>`<div class="msc-mini"><span>${esc(x[0])}</span><b>${esc(x[1])}</b></div>`).join('');$('drawer-details').innerHTML=(model.details||[]).map(x=>`<div class="item"><strong>${esc(x[0])}</strong><span>${esc(x[1])}</span></div>`).join('');$('drawer-actions').innerHTML=(model.actions||[]).map(x=>`<a class="btn ${x.primary?'primary':''}" href="${esc(x.href)}">${esc(x.label)}</a>`).join('');$('msc-drawer').classList.add('open');$('msc-drawer-backdrop').classList.add('open');$('msc-drawer').setAttribute('aria-hidden','false');}
  function bindNodeCards(){document.querySelectorAll('.node').forEach(node=>{if(!node.dataset.nodeKey)node.dataset.nodeKey=node.id.replace('node-','');node.style.cursor='pointer';node.tabIndex=0;node.onclick=e=>{if(e.target.closest('a,button'))return;openDrawer(node.dataset.nodeKey);};node.onkeydown=e=>{if((e.key==='Enter'||e.key===' ')&&!e.target.closest('a,button')){e.preventDefault();openDrawer(node.dataset.nodeKey);}};});}

  function renderActivity(masterDecisions,proposals,ingestEvents,deliveries,receipts,updates,memory,world,brain){
    const rows=[];
    for(const x of masterDecisions||[])rows.push({kind:'decision',title:`${x.action||'decision'} · ${x.target||'Master'}`,detail:x.note||'Owner decision recorded',at:x.created_at,tone:'good'});
    for(const x of proposals||[])rows.push({kind:'proposal',title:x.title||'Proposal',detail:x.summary||x.status||'Draft proposal',at:x.created_at,tone:'warn'});
    for(const x of ingestEvents||[])rows.push({kind:'ingest',title:x.event_type||'Ingest event',detail:x.artifact_id||x.job_id||'ingest',at:x.created_at,tone:x.event_type==='SCANNER_ERROR'?'bad':''});
    for(const x of deliveries||[])rows.push({kind:'delivery',title:`${x.status||'delivery'} · ${x.adapter_id||'adapter'}`,detail:x.receipt_id?`receipt ${x.receipt_id}`:(x.error||x.artifact_id||'handoff attempt'),at:x.finished_at||x.created_at,tone:x.status==='DELIVERED'?'good':(x.status==='FAILED'?'bad':'warn')});
    for(const x of receipts||[])rows.push({kind:'receipt',title:`Receipt · ${x.adapter_id||'sandbox'}`,detail:`${x.person_ref||'unassigned'} · ${x.route||x.artifact_id||'handoff'}`,at:x.received_at,tone:'good'});
    for(const x of (list(memory?.events)||[]).slice(0,8))rows.push({kind:'memory',title:x.event_type||'Memory event',detail:x.payload?.subject||x.payload?.query||x.memory_id||'memory',at:x.created_at,tone:x.event_type==='RECALL'?'good':''});
    for(const x of (list(world?.events)||[]).slice(0,8))rows.push({kind:'world',title:x.event_type||'World event',detail:x.payload?.subject||x.payload?.name||x.subject_ref||'world model',at:x.created_at,tone:x.event_type==='PREDICTION_RESOLVED'?(Number(x.payload?.error||0)>.45?'warn':'good'):''});
    for(const x of (list(brain?.recent)||[]).slice(0,6))rows.push({kind:'brain',title:'Cognitive cycle',detail:`${x.goal} · confidence ${percentage(x.confidence)}`,at:x.created_at,tone:(x.risks||[]).length?'warn':'good'});
    if(updates?.checker?.checked_at_utc)rows.push({kind:'update',title:`Updater · ${updates.status||'checked'}`,detail:updates.checker.detail||'CI-approved channel checked',at:updates.checker.checked_at_utc,tone:updates.status==='CURRENT'?'good':(updates.status==='ERROR'?'bad':'warn')});
    rows.sort((a,b)=>String(b.at||'').localeCompare(String(a.at||'')));$('activity').innerHTML=rows.length?rows.slice(0,24).map(x=>activityItem(x.kind,x.title,x.detail,x.at,x.tone)).join('') :'<div class="notice">No activity observed in available sampled sources.</div>';const activityKnown=[masterDecisions,proposals,ingestEvents,deliveries,receipts,list(memory?.events),list(world?.events),list(brain?.recent)].some(Array.isArray)||Boolean(updates?.checker?.checked_at_utc);metric('event-count',activityKnown?rows.length+' observed':'unknown');
  }

  function renderAttention(queue,ready,adapters,deliveries,people,updates,world,learning){
    const items=[],review=count(queue?.artifacts_active_review_required??queue?.artifacts_review_required),
      quarantine=count(queue?.artifacts_active_quarantine??queue?.artifacts_quarantine),
      approved=Array.isArray(ready)?ready.length:null,adapterCounts=adapterSummary(adapters),
      blocked=adapterCounts?adapterCounts.total-adapterCounts.configured:null,
      failed=Array.isArray(deliveries)&&deliveries.every(x=>typeof x.status==='string')?deliveries.filter(x=>x.status==='FAILED').length:null,
      unassigned=count(people?.summary?.unassigned_artifacts),
      worldError=typeof world?.summary?.average_prediction_error==='number'&&Number.isFinite(world.summary.average_prediction_error)&&world.summary.average_prediction_error>=0&&world.summary.average_prediction_error<=1?world.summary.average_prediction_error:null,
      openPred=count(world?.summary?.open_predictions),learningPending=count(learning?.summary?.pending);
    const incomplete=[review,quarantine,approved,blocked,failed,unassigned,worldError,openPred,learningPending].some(x=>x===null)||
      !updates||typeof updates.status!=='string'||updates.state_connected!==true;
    if(review>0)items.push(['Review required',`${review} staged artifact${review===1?'':'s'} need a decision.`,'/master/ingest','warn']);
    if(learningPending>0)items.push(['Learning candidates',`${learningPending} derived observation${learningPending===1?'':'s'} await evidence review.`,'/master/learning','warn']);
    if(unassigned>0)items.push(['Unassigned people data',`${unassigned} artifact${unassigned===1?'':'s'} need person attribution.`,'/master/node?node=people','warn']);
    if(quarantine>0)items.push(['Quarantine',`${quarantine} artifact${quarantine===1?'':'s'} could not be routed safely.`,'/master/ingest','bad']);
    if(approved>0)items.push(['Ready for handoff',`${approved} approved artifact${approved===1?'':'s'} await downstream delivery in the returned sample.`,'/master/node?node=adapters','good']);
    if(blocked>0)items.push(['Adapters blocked',`${blocked} downstream adapter${blocked===1?'':'s'} are not configured.`,'/master/node?node=adapters','warn']);
    if(failed>0)items.push(['Delivery failures',`${failed} recorded handoff attempt${failed===1?'':'s'} failed in the returned sample.`,'/master/ingest','bad']);
    if(worldError!==null&&worldError>=.45)items.push(['Prediction calibration',`Average resolved prediction error is ${Math.round(worldError*100)}%. Review model assumptions and outcomes.`,'/master/world','warn']);
    if(openPred>0)items.push(['Open predictions',`${openPred} explicit prediction${openPred===1?' is':'s are'} waiting for observed outcomes.`,'/master/world','good']);
    if(updates?.deployment_observation?.checker_state==='UPDATE_AVAILABLE')items.push(['Updater target differs','The recorded checkout differs from the approved target; actual running runtime is unverified.','/master/updates','good']);
    if(updates?.state_connected===true&&['ERROR','DIVERGED','BLOCKED_DIRTY'].includes(updates.status))items.push(['Updater needs attention',updates.checker?.detail||updates.status,'/master/updates','bad']);
    $('attention').innerHTML=(incomplete?'<div class="notice">Partial source evidence. Missing or malformed status is unknown; other observed attention items remain below.</div>':'')+
      (items.length?items.map(([title,text,href,tone])=>`<a class="attention-row ${tone}" href="${href}"><strong>${esc(title)}</strong><span>${esc(text)}</span><b>Open →</b></a>`).join(''):
       (incomplete?'':'<div class="notice">No attention items observed in the sampled sources.</div>'));
  }
  function renderAdapters(adapters){const summary=adapterSummary(adapters);$('adapters').innerHTML=summary&&summary.total?adapters.map(x=>`<a class="adapter-row" href="/master/node?node=adapter&adapter=${encodeURIComponent(x.adapter_id)}"><div><strong>${esc(x.title||x.adapter_id)}</strong><span>${esc((Array.isArray(x.domains)?x.domains:[]).join(' · '))}</span></div><b class="${x.configured?'good':'warn'}">${x.configured?'READY':'BLOCKED'} →</b></a>`).join(''):(summary?'<div class="notice">No adapters in the returned inventory.</div>':'<div class="notice">Adapter status unavailable.</div>');}

  function buildNodeModels(d){
    const {master,health,ingest,adapters,ready,people,identity,learning,medical,generation,sandbox,receipts,updates,deliveries,fabric,brain,logic,memory,world}=d,queue=ingest?.queue||{},adapterCounts=adapterSummary(adapters),configured=adapterCounts?.configured??null,healthState=health?.overall||health?.run?.status||master?.health?.status||'unknown';
    nodeModels={
      master:{kicker:'Core runtime',title:'Master Runtime',state:master?'online':'offline',summary:master?`MSC runtime is responding. Last reported health is ${healthState}; current health is not established.`:'Master API is unavailable.',metrics:[['Health',healthState],['Routes',master?.route_count??'—'],['Safe mode',String(master?.safe_mode??'—')]],details:[['Version',master?.current_version||'runtime'],['Role','Primary Control Center runtime and owner surface.']],actions:[{label:'Open node',href:'/master/node?node=master',primary:true},{label:'Control',href:'/master/control'}]},
      brain:{kicker:'Cognition',title:'Brain Center',state:brain?'online':'offline',summary:brain?`${number(brain.summary?.cycles)} stored cycles with bounded candidate reasoning.`:'Brain Center unavailable.',metrics:[['Cycles',number(brain?.summary?.cycles)],['Feedback',number(brain?.summary?.feedback)],['Logic rules',number(logic?.summary?.enabled)]],details:[['Boundary','Uses memory + read-only world evidence; external execution remains disabled.'],['World mutation','OFF during cognitive cycles']],actions:[{label:'Open Brain Center',href:'/master/brain',primary:true},{label:'World Model',href:'/master/world'}]},
      memory:{kicker:'Memory',title:'Memory Fabric v2',state:memory?'online':'offline',summary:memory?`${number(memory.summary?.active)} active differentiated memories with ${number(memory.summary?.links)} explicit links.`:'Memory Fabric unavailable.',metrics:[['Active',number(memory?.summary?.active)],['Links',number(memory?.summary?.links)],['Consolidations',number(memory?.summary?.consolidations)]],details:[['Kinds','Semantic · episodic · procedural · working · relational · temporal · provenance'],['Deletion','Soft archive; salience decay preserves content.']],actions:[{label:'Open Memory',href:'/master/memory',primary:true},{label:'Brain Center',href:'/master/brain'}]},
      world:{kicker:'Internal model',title:'World Model',state:world?'online':'offline',summary:world?`${number(world.summary?.entities)} entities, ${number(world.summary?.relations)} relations and ${number(world.summary?.open_predictions)} unresolved predictions.`:'World Model unavailable.',metrics:[['Entities',number(world?.summary?.entities)],['Open predictions',number(world?.summary?.open_predictions)],['Avg error',`${percentage(world?.summary?.average_prediction_error)}`]],details:[['Simulation','Counterfactual only; authoritative state is never mutated by simulation.'],['Learning','Resolved prediction error feeds uncertainty, reward, curiosity and Memory Fabric.']],actions:[{label:'Open World Model',href:'/master/world',primary:true},{label:'Run Brain cycle',href:'/master/brain'}]},
      fabrics:{kicker:'Graph',title:'Cognitive Fabrics',state:fabric?'online':'offline',summary:fabric?`${number(fabric.totals?.fabrics)} addressable fabrics with ${number(fabric.totals?.connections)} weighted pathways.`:'Fabric graph unavailable.',metrics:[['Fabrics',number(fabric?.totals?.fabrics)],['Active',number(fabric?.totals?.active_fabrics)],['Pathways',number(fabric?.totals?.connections)]],details:[['Role','Shared activation and pathway substrate for cognitive services.']],actions:[{label:'Open Fabric Map',href:'/master/fabrics',primary:true},{label:'Brain Center',href:'/master/brain'}]},
      learning:{kicker:'Evidence gateway',title:'Learning Fabric',state:learning?(pendingState(learning.summary?.pending)):'offline',summary:learning?`${number(learning.summary?.sources)} sources · ${number(learning.summary?.observations)} derived observations · ${number(learning.summary?.pending)} pending review.`:'Learning Fabric unavailable.',metrics:[['Sources',number(learning?.summary?.sources)],['Candidates',number(learning?.summary?.observations)],['Approved',number(learning?.summary?.approved)]],details:[['Boundary','Derived evidence remains candidate-only until explicit review.'],['Raw bytes','Remain in ingest storage; Learning stores provenance references only.']],actions:[{label:'Open Learning Fabric',href:'/master/learning',primary:true},{label:'Ingest assets',href:'/master/ingest'}]},
      medical:{kicker:'Private health',title:'Medical Node',state:medical?'online':'offline',summary:medical?`${number(medical.summary?.events)} sourced health events across ${number(medical.summary?.people)} people.`:'Medical Node unavailable.',metrics:[['Events',number(medical?.summary?.events)],['Attachments',number(medical?.summary?.attachments)],['Access grants',number(medical?.summary?.access_grants)]],details:[['Role','Longitudinal sourced health record tied to authoritative Human Identity.'],['Diagnostic engine','OFF — records and provenance only.']],actions:[{label:'Open Medical Node',href:'/master/medical',primary:true},{label:'Human Identity',href:'/master/people'}]},
      generators:{kicker:'Output planning',title:'Writing + Video',state:generation?(pendingState(generation.summary?.review_required)):'offline',summary:generation?`${number(generation.summary?.jobs)} generation plans · ${number(generation.summary?.review_required)} awaiting provider/review.`:'Generator registry unavailable.',metrics:[['Writing',number(generation?.summary?.writing)],['Video',number(generation?.summary?.video)],['Completed',number(generation?.summary?.completed)]],details:[['Context','Resolved Human Identity + approved Learning only.'],['Medical context','EXCLUDED'],['Provider','Not bundled; no silent execution.']],actions:[{label:'Open Generators',href:'/master/generators',primary:true},{label:'Learning context',href:'/master/learning'}]},
      ingest:{kicker:'Boundary',title:'Ingest Node',state:ingest?'online':'offline',summary:ingest?`${number(queue.jobs_total)} jobs are known; ${number(queue.artifacts_active_review_required??queue.artifacts_review_required)} need review.`:'Ingest API is unavailable.',metrics:[['Jobs',number(queue.jobs_total)],['Review',number(queue.artifacts_active_review_required??queue.artifacts_review_required)],['Quarantine',number(queue.artifacts_active_quarantine??queue.artifacts_quarantine)]],details:[['Mode',ingest?.mode||'—'],['Boundary','Stages/classifies exports; does not open downstream SQLite stores.']],actions:[{label:'Open node',href:'/master/node?node=ingest',primary:true},{label:'Open queue',href:'/master/ingest'}]},
      people:{kicker:'Identity',title:'Human Identity',state:identity?(pendingState(identity.summary?.pending_review)):'offline',summary:identity?`${number(identity.summary?.people)} authoritative people with ${number(identity.summary?.assertions)} provenance-preserving assertions.`:'Human Identity store is unavailable.',metrics:[['People',number(identity?.summary?.people)],['Assertions',number(identity?.summary?.assertions)],['Pending',number(identity?.summary?.pending_review)]],details:[['Relationships',number(identity?.summary?.relationships)],['Routing overlay',people?`${number(people.summary?.people_known)} ingest identities · ${number(people.summary?.unassigned_artifacts)} unassigned`:'unavailable'],['Boundary','Self-validation preserves original evidence; corrections append rather than overwrite.']],actions:[{label:'Open Human Identity',href:'/master/people',primary:true},{label:'Ingest routing',href:'/master/ingest'}]},
      adapters:{kicker:'Handoff',title:'Destination Adapters',state:configured===null?'offline':configured?'online':'blocked',summary:adapterCounts?`${configured}/${adapterCounts.total} observed downstream adapters are configured.`:'Adapter inventory unavailable.',metrics:[['Configured',adapterCounts?`${configured}/${adapterCounts.total}`:'unknown'],['Ready sample',listCount(ready)],['Delivered sample',deliveryCount(deliveries)]],details:[['Boundary','Destination-specific API delivery with receipt/idempotency semantics.']],actions:[{label:'Open node',href:'/master/node?node=adapters',primary:true},{label:'Adapter queue',href:'/master/ingest'}]},
      sandbox:{kicker:'Receipt',title:'Handoff Lab',state:sandbox?'online':'offline',summary:sandbox?`${number(sandbox.receipts_total)} delivery receipts are recorded in the non-authoritative sandbox.`:'Receipt sandbox is unavailable.',metrics:[['Receipts',number(sandbox?.receipts_total)],['People seen',number(sandbox?.people_seen)],['Recent sample',listCount(receipts)]],details:[['Storage','Receipt metadata only; delivered file bytes are not exposed by this surface.']],actions:[{label:'Open node',href:'/master/node?node=sandbox',primary:true},{label:'Handoff Lab',href:'/master/handoff-lab'}]},
      connector:{kicker:'Edge',title:'Secure Connector',state:'unknown',summary:'Trusted edge status is resolved from the current device session.',metrics:[['State','CHECKING'],['Authentication','Not verified here'],['Master exposure','Not verified here']],details:[['Boundary','Connector is the trust boundary; Master is not published directly.']],actions:[{label:'Open Connector',href:'/master/connector',primary:true},{label:'Remote access',href:'/master/remote'}]},
      updates:{kicker:'Lifecycle',title:'Update Center',state:updates?.deployment_observation?.checker_state==='ERROR'?'error':'degraded',summary:'Updater records only; actual running revision, image and live readiness unknown.',metrics:[['Checker record',observedCheckerState(updates?.deployment_observation?.checker_state)],['Checkout record',observedRevision(updates?.deployment_observation?.checkout_revision)],['Approved target',observedRevision(updates?.deployment_observation?.approved_target_revision)]],details:[['Channel',updates?.channel||'deploy-approved'],['Last check',stamp(updates?.runtime?.last_check)],['Safety','CI-approved target · health gate · rollback.']],actions:[{label:'Open Update Center',href:'/master/updates',primary:true}]}
    };
  }

  function renderTopology(){
    const panel=$('topology-evidence');if(!panel)return;
    const report=topologySample;
    const unavailable=()=>{panel.mscTopologyProjection=null;panel.innerHTML='<div class="notice">Topology evidence unavailable or refreshing; current health unknown.</div>';if($('native-health-summary'))$('native-health-summary').textContent='Independent native health: unknown or refreshing.';};
    const record=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
    const text=v=>typeof v==='string'&&v.trim().length>0;
    if(!record(report)||!Array.isArray(report.nodes)||report.nodes.length>128||
       !Array.isArray(report.edges)||report.edges.length>256||
       !Array.isArray(report.concerns)||report.concerns.length>128||
       report.nodes.some(n=>!record(n)||!text(n.id))||
       new Set(report.nodes.map(n=>n.id)).size!==report.nodes.length||
       report.edges.some(e=>!record(e)||!text(e.dependent)||!text(e.dependency)||!text(e.source))||
       report.concerns.some(x=>!record(x)||!text(x.node)||!Array.isArray(x.potential_dependents)||
          x.potential_dependents.length>128||x.potential_dependents.some(d=>!text(d)))){
      unavailable();return;
    }
    const elapsed=(performance.now()-topologyReceived)/1000;
    const clockValid=Number.isFinite(elapsed)&&elapsed>=0;
    const concerns=new Map(report.concerns.map(x=>[x.node,x]));
    const ids=new Set(report.nodes.map(n=>n.id));
    if(concerns.size!==report.concerns.length||
       report.edges.some(e=>!ids.has(e.dependent)||!ids.has(e.dependency))||
       report.concerns.some(x=>!ids.has(x.node)||!text(x.reason)||x.potential_dependents.some(d=>!ids.has(d)))){
      unavailable();return;
    }
    const expanded=new Set(Array.from(panel.querySelectorAll?.('details[data-topology-node][open]')||[],
         item=>item.dataset.topologyNode));
    const stableRows=[];const ages=[];let verifiedHealthy=0,verifiedUnhealthy=0,unknownHealth=0;
    const html=report.nodes.map((node,index)=>{
      const rawAge=node.evidence_age_seconds;
      const age=clockValid&&Number.isFinite(rawAge)&&rawAge>=0&&Number.isFinite(rawAge+elapsed)?rawAge+elapsed:null;
      const ttl=node.freshness_ttl_seconds;
      const ttlValid=Number.isFinite(ttl)&&ttl>0;
      const metadataValid=text(node.source_revision)&&text(node.last_observation_at)&&
          node.source_revision.length<=128&&node.last_observation_at.length<=128&&
          /(?:Z|[+-]\d{2}:\d{2})$/.test(node.last_observation_at)&&
          Number.isFinite(Date.parse(node.last_observation_at))&&age!==null&&ttlValid;
      const claimsCurrent=node.freshness==='current';
      const expired=claimsCurrent&&metadataValid&&age>=ttl;
      const current=node.health_current===true&&node.evidence==='native_health_http'&&claimsCurrent&&
          metadataValid&&!expired&&['healthy','unhealthy'].includes(node.health);
      const unverified=claimsCurrent&&!current&&!expired;
      const health=current?node.health:'unknown';if(health==='healthy')verifiedHealthy++;else if(health==='unhealthy')verifiedUnhealthy++;else unknownHealth++;
      const freshness=expired?'stale':unverified?'unverified':node.freshness||'unknown';
      const reason=expired?'observation expired':unverified?'current observation unverified':node.blocked_reason||concerns.get(node.id)?.reason||(current?'none observed':'health unverified');
      const impact=(concerns.get(node.id)?.potential_dependents||[]).join(', ')||'—';
      const links=report.edges.filter(e=>e.dependent===node.id).map(e=>e.dependency+' ('+e.source+')').join(', ')||'—';
      const source=node.last_observation_source||node.evidence||'unverified';
      const reach=expired||unverified||node.freshness==='stale'||node.freshness==='pending'?'unknown':node.reachability;
      const ageText=age===null?'unknown':Math.floor(age)+'s';ages.push(ageText);
      stableRows.push([node.id,health,freshness,reason,source,node.source_revision||'—',stamp(node.last_observation_at),
                       reach,node.storage||'—',links,impact]);
      return `<details class="item" data-topology-node="${esc(node.id)}"${expanded.has(node.id)?' open':''}><summary><strong>${esc(node.id)}</strong> · health: ${esc(health)} · ${esc(freshness)} · ${esc(reason)}</summary><div>Source: ${esc(source)} · revision: ${esc(node.source_revision||'—')}</div><div>Last observation: ${esc(stamp(node.last_observation_at))} · age: <span data-topology-age="${index}">${esc(ageText)}</span></div><div>Reachability: ${esc(reach)} · storage: ${esc(node.storage||'—')}</div><div>Dependencies: ${esc(links)}</div><div>Potential dependents: ${esc(impact)}</div></details>`;
    }).join('')||'<div class="notice">No topology nodes observed.</div>';
    if($('native-health-summary'))$('native-health-summary').textContent='Independent native observations: '+verifiedHealthy+' verified healthy · '+verifiedUnhealthy+' verified unhealthy · '+unknownHealth+' unknown. Not a whole-system health certificate.';
    const key=JSON.stringify(stableRows);
    if(panel.mscTopologyProjection===key&&typeof panel.querySelectorAll==='function'){
      for(const label of panel.querySelectorAll('[data-topology-age]')){
        const index=Number(label.dataset.topologyAge);
        if(Number.isInteger(index)&&index>=0&&index<ages.length&&label.textContent!==ages[index])
          label.textContent=ages[index];
      }
      return;
    }
    panel.mscTopologyProjection=key;panel.innerHTML=html;
  }
  function loadTopology(epoch,quiet=false){
    if(!quiet||!topologySample){topologySample=null;renderTopology();}
    topologyOutstanding++;
    const topologyStarted=performance.now();
    return req('/api/master/topology').then(report=>{
      if(epoch!==refreshEpoch)return;
      if(report?.schema==='MSC-MASTER-TOPOLOGY-1.0'&&Array.isArray(report.nodes)&&report.nodes.length<=128&&Array.isArray(report.edges)&&report.edges.length<=256){
        topologySample=report;topologyReceived=topologyStarted;renderTopology();
      }else{topologySample=null;renderTopology();}
    }).catch(()=>{if(epoch===refreshEpoch){topologySample=null;renderTopology();}})
      .finally(()=>{topologyOutstanding--;});
  }
  const DASHBOARD_SOURCES=Object.freeze([
    ['Master status','/api/master/status'],['Master health','/api/master/health'],['Decisions','/api/master/decisions'],['Proposals','/api/master/proposals'],
    ['Ingest summary','/api/ingest/summary'],['Adapters','/api/ingest/adapters'],['Ready sample','/api/ingest/ready?limit=100'],['Ingest events','/api/ingest/events'],
    ['Delivery sample','/api/ingest/deliveries?limit=100'],['People routing','/api/ingest/people?limit=5000'],
    ['Receipt sandbox','/api/sandbox/summary'],['Receipt sample','/api/sandbox/receipts?limit=100'],['Update status','/api/update/status'],
    ['Fabric','/api/fabric/state?event_limit=20&memory_limit=10'],['Brain','/api/brain/state'],['Logic','/api/logic/state'],
    ['Memory','/api/memory/state?limit=20'],['World','/api/world/state?limit=20'],['Identity','/api/identity/state'],
    ['Learning','/api/learning/state?limit=20'],['Medical','/api/medical/state'],['Generation','/api/generation/state?limit=20']
  ]);
  function markSourceCardsStale(){
    // Only sampled source cards; never overwrite the independent connector trust.
    const keys=['master','brain','memory','world','fabrics','learning','medical','generators','ingest','people','adapters','sandbox','updates'];
    let drawerChanged=false;
    for(const key of keys){
      const card=$('node-'+key);
      if(card&&['responding','review','review-unknown','blocked','degraded','error'].includes(card.dataset.state)){
        card.dataset.state='stale';
        const badge=card.querySelector('[data-role="state"]');
        if(badge)badge.textContent=nodeStateLabel('stale',key);
      }
      const model=nodeModels[key];
      if(model&&['online','review','review-unknown','blocked','degraded','error'].includes(model.state)){
        nodeModels[key]={...model,state:'stale',summary:'Historical response; refresh required. '+model.summary};
        if(activeDrawerNode===key)drawerChanged=true;
      }
    }
    if(drawerChanged)openDrawer(activeDrawerNode);
  }
  function renderSourceEvidence(){
    const panel=$('dashboard-source-evidence');if(!panel)return;
    if(!sourceEvidenceSnapshot){panel.textContent='Refreshing or no source evidence; previously displayed counts are not current observations.';return;}
    const elapsed=(performance.now()-sourceEvidenceSnapshot.started)/1000;
    const timeKnown=Number.isFinite(elapsed)&&elapsed>=0;
    const stale=!timeKnown||elapsed>=30;
    const age=timeKnown?Math.floor(elapsed)+'s':'unknown';
    const lines=sourceEvidenceSnapshot.rows.map(row=>row.label+': '+(row.available?
       stale?'stale local response':'response observed; source health unverified':'unavailable/unknown'));
    const prefix=(stale?'STALE SAMPLE. ':'')+'Local request age '+age+'. Counts are sampled responses, not verified live health. ';
    const next=prefix+lines.join(' · ');
    if(panel.textContent!==next)panel.textContent=next;
    if(stale){
      if($('overall')){$('overall').textContent='STALE RESPONSE';$('overall').dataset.state='stale';}
      metric('system-state','STALE','warn');
      markSourceCardsStale();
    }
  }
  function projectReviewSample(rows, field, allowed){
    if(!Array.isArray(rows)||rows.length>200)return null;
    const counts=Object.fromEntries([...allowed,'unknown'].map(k=>[k,0]));
    for(const row of rows){
      const value=row&&typeof row==='object'?row[field]:null;
      counts[allowed.includes(value)?value:'unknown']++;
    }
    return {count:rows.length,limitReached:rows.length===200,counts};
  }
  function renderReviewOverview(){
    const panel=$('dashboard-review-overview');if(!panel)return;
    if(!reviewOverviewSnapshot){panel.textContent='Review evidence unavailable or refreshing. No current approval state inferred.';return;}
    const {epoch,started,proposals,decisions}=reviewOverviewSnapshot;
    const elapsed=(performance.now()-started)/1000;
    const timeValid=Number.isFinite(elapsed)&&elapsed>=0;
    const stale=!timeValid||elapsed>=30;
    function summary(name,sample){
      if(!sample)return name+': unavailable (counts unknown).';
      return name+': '+sample.count+' observed in the bounded sample; '+
        Object.entries(sample.counts).map(([k,v])=>k+' '+v).join(', ')+
        (sample.limitReached?'. Source sample limit reached; additional records may exist.':'. Not a global authorization count.');
    }
    const text=(stale?'Historical review sample; refresh required. ':'')+'Local refresh '+epoch+
      ', request age '+(timeValid?Math.floor(elapsed)+'s':'unknown')+'. '+
      summary('Proposals',proposals)+' '+summary('Decisions',decisions)+
      ' Draft/deferred proposals remain review candidates; an approved record does not prove execution or deployment. Use the existing owner control surface to inspect decisions.';
    if(panel.textContent!==text)panel.textContent=text;
  }
  function renderDeploymentOverview(){
    const panel=$('dashboard-deployment-overview');if(!panel)return;
    const sample=deploymentOverviewSnapshot;
    const unavailable='Deployment observation unavailable or refreshing. Actual running revision, image and live readiness unknown.';
    if(!sample||sample.epoch!==refreshEpoch){panel.textContent=unavailable;return;}
    const {started,report}=sample;
    if(!report||report.schema!=='MSC-DEPLOYMENT-OBSERVATION-1.0'||report.actual_runtime_verified!==false||
       report.actual_running_revision!==null||report.actual_running_image!==null||report.live_readiness!=='unknown'||
       report.grants_authority!==false){panel.textContent=unavailable;return;}
    const sha=x=>typeof x==='string'&&/^[0-9a-f]{40}$/.test(x)?x:'unknown';
    const state=(v,allowed)=>allowed.includes(v)?v:'unknown';
    const checkout=sha(report.checkout_revision),target=sha(report.approved_target_revision),record=sha(report.recorded_deployed_revision);
    const alignment=target==='unknown'||record==='unknown'?'unknown':target===record?'record matches target':'record differs from target';
    const elapsed=(performance.now()-started)/1000;
    const stale=!Number.isFinite(elapsed)||elapsed<0||elapsed>=30;
    const text=(stale?'Historical response sample. ':'Local response age '+Math.floor(elapsed)+'s. ')+
      'Recorded checkout: '+checkout+' · Approved target record: '+target+' · Recorded deployed: '+record+
      ' · Attempted revision: '+sha(report.attempted_revision)+' · Recorded rollback: '+sha(report.recorded_rollback_revision)+
      ' · Alignment: '+alignment+' · Deployment record: '+state(report.recorded_deployment_state,['DEPLOYED','HEALTHY','ROLLED_BACK','ROLLBACK_UNHEALTHY','FAILED','ERROR','DEPLOYING'])+
      ' · Actual running revision, image and live readiness unknown. Records do not establish actual deployment or authority.';
    if(panel.textContent!==text)panel.textContent=text;
  }
  async function refresh({quiet=false}={}){
    refreshOutstanding++;
    try{
    const epoch=++refreshEpoch;
    loadTopology(epoch,quiet);
    if(!quiet)$('message').textContent='Refreshing dashboard…';
    const started=performance.now();
    sourceEvidenceSnapshot=null;renderSourceEvidence();reviewOverviewSnapshot=null;renderReviewOverview();deploymentOverviewSnapshot=null;renderDeploymentOverview();
    if($('overall')){$('overall').textContent='REFRESHING';$('overall').dataset.state='refreshing';}
    metric('system-state','REFRESHING','warn');
    const results=await Promise.allSettled(DASHBOARD_SOURCES.map(([,url])=>req(url)));
    if(epoch!==refreshEpoch)return;
    const val=i=>sourceValue(results[i]);
    sourceEvidenceSnapshot={started,rows:DASHBOARD_SOURCES.map(([label],i)=>({label,available:val(i)!==null}))};
    const master=val(0),health=val(1),decisions=list(val(2)?.items),proposals=list(val(3)?.items),ingest=val(4),adapters=list(val(5)?.adapters),ready=list(val(6)?.envelopes),events=list(val(7)?.events),deliveries=list(val(8)?.deliveries),people=val(9),sandbox=val(10),receipts=list(val(11)?.receipts),updates=val(12),fabric=val(13),brain=val(14),logic=val(15),memory=val(16),world=val(17),identity=val(18),learning=val(19),medical=val(20),generation=val(21);
    deploymentOverviewSnapshot={epoch,started,report:updates?.deployment_observation};renderDeploymentOverview();
    reviewOverviewSnapshot={epoch,started,
      proposals:projectReviewSample(proposals,'status',['draft','deferred','approved','rejected','completed']),
      decisions:projectReviewSample(decisions,'action',['approve','reject','defer'])};
    renderReviewOverview();
    const availableCount=sourceEvidenceSnapshot.rows.filter(row=>row.available).length;
    const aggregate=availableCount===DASHBOARD_SOURCES.length?'RESPONSES OBSERVED':availableCount?'PARTIAL RESPONSE':'UNAVAILABLE';
    const queue=ingest?.queue||{},masterOnline=Boolean(master),ingestOnline=Boolean(ingest),identityOnline=Boolean(identity),sandboxOnline=Boolean(sandbox),healthState=health?.overall||health?.run?.status||master?.health?.status||'unknown',adapterCounts=adapterSummary(adapters),configured=adapterCounts?.configured??null;
    metric('system-state',aggregate,'warn');metric('review-count',number(queue.artifacts_active_review_required??queue.artifacts_review_required),'warn');metric('ready-count',listCount(ready),'warn');metric('adapter-count',adapterCounts?`${configured}/${adapterCounts.total}`:'unknown','warn');metric('receipt-count',number(sandbox?.receipts_total),'warn');
    setNode('node-master',masterOnline?'online':'offline',masterOnline?`${master.current_version||'runtime'} · last reported health ${healthState}`:'Master API unavailable');
    setNode('node-brain',brain?'online':'offline',brain?`${number(brain.summary?.cycles)} cycles · ${number(logic?.summary?.enabled)} enabled rules · ${number(world?.summary?.open_predictions)} open predictions`:'Brain Center unavailable');
    setNode('node-memory',memory?'online':'offline',memory?`${number(memory.summary?.active)} active · ${number(memory.summary?.links)} links · ${number(memory.summary?.consolidations)} consolidations`:'Memory Fabric unavailable');
    setNode('node-world',world?'online':'offline',world?`${number(world.summary?.entities)} entities · ${number(world.summary?.relations)} relations · ${percentage(world.summary?.average_prediction_error)} avg prediction error`:'World Model unavailable');
    setNode('node-fabrics',fabric?'online':'offline',fabric?`${number(fabric.totals?.fabrics)} fabrics · ${number(fabric.totals?.connections)} pathways · ${number(fabric.totals?.active_fabrics)} active`:'Fabric graph unavailable');
    setNode('node-learning',learning?(pendingState(learning.summary?.pending)):'offline',learning?`${number(learning.summary?.sources)} sources · ${number(learning.summary?.observations)} candidates · ${number(learning.summary?.pending)} pending`:'Learning Fabric unavailable');
    setNode('node-medical',medical?'online':'offline',medical?`${number(medical.summary?.events)} events · ${number(medical.summary?.people)} people · ${number(medical.summary?.attachments)} attachments`:'Medical Node unavailable');
    setNode('node-generators',generation?(pendingState(generation.summary?.review_required)):'offline',generation?`${number(generation.summary?.writing)} writing · ${number(generation.summary?.video)} video · ${number(generation.summary?.review_required)} review/provider`:'Generator registry unavailable');
    setNode('node-ingest',ingestOnline?'online':'offline',ingestOnline?`${number(queue.jobs_total)} jobs · ${number(queue.artifacts_active_review_required??queue.artifacts_review_required)} review`:'Ingest API unavailable');setNode('node-people',identityOnline?(pendingState(identity.summary?.pending_review)):'offline',identityOnline?`${number(identity.summary?.people)} people · ${number(identity.summary?.assertions)} assertions · ${number(identity.summary?.pending_review)} pending`:'Human Identity store unavailable');setNode('node-adapters',configured===null?'offline':configured?'online':'blocked',adapterCounts?`${configured}/${adapterCounts.total} observed configured · ${listCount(ready)} ready in sample`:'Adapter inventory unavailable');setNode('node-sandbox',sandboxOnline?'online':'offline',sandboxOnline?`${number(sandbox.receipts_total)} receipts · ${number(sandbox.people_seen)} people seen`:'Receipt sandbox unavailable');setNode('node-connector','unknown','Secure Connector trust is separate from runtime health; status is not verified here');setNode('node-updates','degraded',updates?.deployment_observation?`Updater record: ${observedCheckerState(updates.deployment_observation.checker_state)} · actual runtime unknown`:'Updater record unavailable; actual runtime unknown');
    $('runtime-note').textContent=masterOnline?`Master ${master.current_version||'runtime'} · ${master.route_count??'—'} routes · safe mode ${String(master.safe_mode)}`:'Master runtime status is unavailable.';$('ingest-note').textContent=ingestOnline?`Ingest ${ingest.mode||'STAGE_ONLY'} · ${number(queue.jobs_total)} jobs · ${number(queue.artifacts_active_quarantine??queue.artifacts_quarantine)} quarantine`:'Ingest is unavailable; its dedicated UI can still fall back to fixture mode.';
    renderAdapters(adapters);renderAttention(queue,ready,adapters,deliveries,people,updates,world,learning);renderActivity(decisions,proposals,events,deliveries,receipts,updates,memory,world,brain);buildNodeModels({master,health,ingest,adapters,ready,people,identity,learning,medical,generation,sandbox,receipts,updates,deliveries,fabric,brain,logic,memory,world});if(activeDrawerNode)openDrawer(activeDrawerNode);
    $('last-refresh').textContent=new Date().toLocaleTimeString();$('overall').textContent=aggregate;$('overall').dataset.state=availableCount===DASHBOARD_SOURCES.length?'observed':availableCount?'partial':'unknown';$('overall').className='pill status-pill';if(!quiet)$('message').textContent=`${availableCount} of ${DASHBOARD_SOURCES.length} sampled source responses available. See source evidence and topology for gaps.`;
    renderSourceEvidence();
    }finally{refreshOutstanding--;}
  }
  let healthBusy=false;
  const HEALTH_WAIT_MS=20000;
  function healthFeedback(state,message){
    const result=$('health-result'),button=$('health');
    if(result){result.textContent=message;result.dataset.state=state;}
    if(button){button.disabled=healthBusy;button.textContent=healthBusy?'Running health…':'Run health';button.setAttribute?.('aria-busy',String(healthBusy));}
  }
  function reportedHealthOutcome(x){
    if(!x||x.ok===false||!['healthy','degraded','failed'].includes(x.overall)||
       !x.run||typeof x.run.id!=='string'||!x.run.id||x.run.status!==x.overall||
       !Array.isArray(x.checks)||!x.checks.length||x.checks.length>2000||
       x.checks.some(c=>!c||c.run_id!==x.run.id||!['pass','warn','fail'].includes(c.status)))return null;
    const derived=x.checks.some(c=>c.status==='fail')?'failed':x.checks.some(c=>c.status==='warn')?'degraded':'healthy';
    return derived===x.overall?derived:null;
  }
  async function runHealth(){
    if(healthBusy)return;
    healthBusy=true;
    healthFeedback('running','Checking Master health…');
    let timeout,controller,timedOut=false,refreshAfter=false;
    try{
      controller=new AbortController();
      const request=(async()=>{
        const response=await fetch('/api/master/health',{method:'POST',cache:'no-store',
          headers:{'Content-Type':'application/json'},body:'{}',signal:controller.signal});
        if(!response.ok)throw Error('health_request_not_confirmed');
        return response.json();
      })();
      const deadline=new Promise((_,reject)=>{
        timeout=setTimeout(()=>{timedOut=true;controller.abort();reject(Error('health_wait_expired'));},HEALTH_WAIT_MS);
      });
      const x=await Promise.race([request,deadline]);
      const reported=reportedHealthOutcome(x);
      if(!reported){
        healthFeedback('unknown','Health response could not be verified. No result inferred.');
      }else{
        const outcome=reported.toUpperCase();
        healthFeedback(reported==='failed'?'failed':reported==='degraded'?'review':'reported',
          'Master check reported '+outcome+' · '+x.checks.length+' checks. This is not a whole-system health certificate.');
        refreshAfter=true;
      }
    }catch(_){
      healthFeedback('unknown',timedOut?'Health request timed out; server outcome unknown. Check the latest result before retrying.':
        'Health check response unavailable; server outcome unknown. No automatic retry.');
    }finally{
      if(timeout!==undefined)clearTimeout(timeout);
      healthBusy=false;
      const button=$('health');if(button){button.disabled=false;button.textContent='Run health';button.setAttribute?.('aria-busy','false');}
    }
    if(refreshAfter&&refreshOutstanding===0&&topologyOutstanding===0)refresh({quiet:true}).catch(()=>{});
  }
  async function scanIngest(){$('message').textContent='Scanning ingest drop…';try{const x=await post('/api/ingest/scan',{});$('message').textContent=`Ingest scan complete · ${(x.processed||[]).length} processed · ${(x.errors||[]).length} errors.`;await refresh({quiet:true});}catch(e){$('message').textContent=`Ingest scan unavailable: ${e.message}`;}}
  function autoRefreshTick(){
    if(document.hidden||refreshOutstanding>0||topologyOutstanding>0)return;
    return refresh({quiet:true}).catch(()=>{});
  }
  function toggleAuto(){if(autoTimer){clearInterval(autoTimer);autoTimer=null;$('auto').textContent='Auto refresh: off';return;}autoTimer=setInterval(autoRefreshTick,15000);$('auto').textContent='Auto refresh: 15s';}
  function refreshTopologyAge(){
    const report=topologySample;
    if(!report||!Array.isArray(report.nodes)||report.nodes.length>128||!$('topology-evidence'))return;
    const elapsed=(performance.now()-topologyReceived)/1000;
    const clockValid=Number.isFinite(elapsed)&&elapsed>=0;
    let changed=false;
    const nodes=report.nodes.map(n=>{
      if(!n||typeof n!=='object'||n.freshness!=='current')return n;
      const age=n.evidence_age_seconds,ttl=n.freshness_ttl_seconds;
      const valid=clockValid&&Number.isFinite(age)&&age>=0&&Number.isFinite(age+elapsed)&&
          Number.isFinite(ttl)&&ttl>0;
      if(valid&&age+elapsed<ttl)return n;
      changed=true;
      return {...n,health_current:false,freshness:valid?'stale':'unverified',
              health:'unknown',reachability:'unknown',
              blocked_reason:valid?'observation expired':'current observation unverified'};
    });
    if(changed){topologySample={...report,nodes};renderTopology();return;}
    // Keep visible ages moving without replacing details, losing expansion or
    // fetching/recomputing the topology between samples.
    const panel=$('topology-evidence');
    for(const label of panel.querySelectorAll?.('[data-topology-age]')||[]){
      const index=Number(label.dataset.topologyAge),node=nodes[index];
      if(!Number.isInteger(index)||index<0||!node)continue;
      const age=node.evidence_age_seconds;
      const valid=clockValid&&Number.isFinite(age)&&age>=0&&Number.isFinite(age+elapsed);
      const next=valid?Math.floor(age+elapsed)+'s':'unknown';
      if(label.textContent!==next)label.textContent=next;
    }
  }
  setInterval(refreshTopologyAge,1000);
  setInterval(renderSourceEvidence,1000);
  setInterval(renderReviewOverview,1000);
  setInterval(renderDeploymentOverview,1000);
  ensureUpdatesNav();ensureUpdateNode();ensureDrawer();bindNodeCards();$('refresh').onclick=()=>refresh().catch(e=>$('message').textContent=`Refresh failed: ${e.message}`);$('health').onclick=runHealth;$('scan').onclick=scanIngest;$('auto').onclick=toggleAuto;refresh().catch(e=>$('message').textContent=`Initial load failed: ${e.message}`);
})();
