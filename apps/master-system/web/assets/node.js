(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const number = value => Number.isFinite(Number(value)) ? Number(value) : 0;
  const stamp = value => { const d = new Date(value); return value && !Number.isNaN(d.getTime()) ? d.toLocaleString() : (value || '—'); };
  const params = new URLSearchParams(location.search);
  const node = (params.get('node') || 'master').toLowerCase();
  const adapterId = params.get('adapter') || '';
  const personRef = params.get('person') || '';
  const entityId = params.get('id') || '';
  let autoTimer = null;
  let actionHandler = null;

  async function req(url, options={}) {
    const r = await fetch(url, {cache:'no-store', ...options});
    let j = {}; try { j = await r.json(); } catch (_) {}
    if (!r.ok) throw new Error(j.detail || j.error || `${r.status} ${r.statusText}`);
    return j;
  }
  const post = (url, body={}) => req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const settled = async urls => Promise.allSettled(urls.map(url => req(url)));
  const value = (rows, i) => rows[i]?.status === 'fulfilled' ? rows[i].value : null;
  const lane = text => `<div class="item"><strong>${esc(text)}</strong></div>`;
  const activity = (title, detail, at, tone='') => `<div class="activity-row"><div><strong class="${tone}">${esc(title)}</strong><span>${esc(detail)}</span><small>${esc(stamp(at))}</small></div></div>`;
  const artifactHref = id => `/master/node?node=artifact&id=${encodeURIComponent(id || '')}`;
  const jobHref = id => `/master/node?node=job&id=${encodeURIComponent(id || '')}`;
  const receiptHref = id => `/master/node?node=receipt&id=${encodeURIComponent(id || '')}`;
  const personHref = ref => `/master/node?node=person&person=${encodeURIComponent(ref || 'unassigned')}`;
  const adapterHref = id => `/master/node?node=adapter&adapter=${encodeURIComponent(id || '')}`;

  function configure(meta) {
    $('eyebrow').textContent = meta.eyebrow;
    $('node-title').textContent = meta.title;
    $('node-description').textContent = meta.description;
    $('flow-title').textContent = meta.title;
    $('full-surface').href = meta.href || '/master/dashboard';
    $('full-surface').textContent = meta.hrefLabel || 'Open full surface';
    $('primary-action').textContent = meta.actionLabel || 'Action unavailable';
    $('primary-action').disabled = !meta.action;
    actionHandler = meta.action || null;
  }

  function render(model) {
    $('node-status').textContent = String(model.state || 'unknown').toUpperCase();
    $('node-status').dataset.state = model.state || 'degraded';
    $('flow-detail').textContent = model.detail || '—';
    for (let i=0;i<4;i++) {
      const m=(model.metrics || [])[i] || {label:'—',value:'—'};
      $(`metric-label-${i}`).textContent = m.label;
      $(`metric-${i}`).textContent = m.value;
      $(`metric-${i}`).className = `value ${m.tone || ''}`.trim();
    }
    $('inputs').innerHTML = (model.inputs || []).map(lane).join('') || lane('No live inputs');
    $('outputs').innerHTML = (model.outputs || []).map(lane).join('') || lane('No live outputs');
    $('facts').innerHTML = (model.facts || []).map(x=>`<div class="fact"><span>${esc(x[0])}</span><strong>${esc(x[1])}</strong></div>`).join('') || '<div class="notice">No runtime facts available.</div>';
    $('capabilities').innerHTML = (model.capabilities || []).map(x=>`<div class="cap"><strong>${esc(x.title || x)}</strong>${x.detail ? `<span>${esc(x.detail)}</span>` : ''}</div>`).join('') || '<div class="notice">No capabilities published.</div>';
    $('children-title').textContent = model.childrenTitle || 'Child entities';
    $('children').innerHTML = (model.children || []).map(x=>`<a class="child" href="${esc(x.href || '#')}"><div><strong>${esc(x.title)}</strong><span>${esc(x.detail || '')}</span></div><b class="${esc(x.tone || '')}">${esc(x.state || 'OPEN')} →</b></a>`).join('') || '<div class="notice">No child entities for this node.</div>';
    $('activity').innerHTML = (model.activity || []).slice(0,20).map(x=>activity(x.title,x.detail,x.at,x.tone)).join('') || '<div class="notice">No recent activity.</div>';
    $('message').textContent = model.message || 'Node state loaded.';
    $('last-refresh').textContent = new Date().toLocaleTimeString();
  }

  async function loadMaster() {
    configure({eyebrow:'Core runtime node',title:'Master Runtime',description:'The local orchestration and governance runtime. Inspect health, routes, decisions, proposals, and safety state from one node view.',href:'/master/control',hrefLabel:'Open Control',actionLabel:'Run health',action:async()=>{await post('/api/master/health',{}); await refresh();}});
    const rows = await settled(['/api/master/status','/api/master/health','/api/master/routes','/api/master/decisions','/api/master/proposals']);
    const s=value(rows,0), h=value(rows,1), routes=value(rows,2)?.items||[], decisions=value(rows,3)?.items||[], proposals=value(rows,4)?.items||[];
    const online=Boolean(s); const health=h?.overall||h?.run?.status||'unknown';
    return {state:online?'online':'offline',detail:online?`${s.current_version||'runtime'} · health ${health}`:'Master API unavailable',metrics:[{label:'State',value:online?'ONLINE':'OFFLINE',tone:online?'ok':'warn'},{label:'Health',value:health},{label:'Routes',value:routes.length||s?.route_count||0},{label:'Safe mode',value:String(s?.safe_mode??'—'),tone:s?.safe_mode?'ok':'warn'}],inputs:['Owner actions','Project state','Route registry','Health checks'],outputs:['Status API','Audit decisions','Draft proposals','Integrated service control'],facts:[['Version',s?.current_version||'—'],['Slice',s?.current_slice||'—'],['Storage',s?.storage||'SQLite'],['Route count',routes.length||s?.route_count||0],['Safe mode',String(s?.safe_mode??'—')],['Health',health]],capabilities:[{title:'Run health',detail:'Execute the explicit Master health check.'},{title:'Inspect routes',detail:'See registered platform surfaces and contracts.'},{title:'Review decisions',detail:'Trace owner approvals, deferrals, and rejects.'},{title:'Proposal boundary',detail:'Store proposals without automatic execution.'}],children:routes.slice(0,8).map(r=>({title:r.title||r.name||r.route||'Route',detail:r.route||r.path||'',state:'ROUTE',href:r.route||r.path||'/master'})),childrenTitle:'Registered surfaces',activity:[...decisions.map(x=>({title:`Decision · ${x.action||'recorded'}`,detail:x.target||x.note||'Master',at:x.created_at,tone:'tone-good'})),...proposals.map(x=>({title:'Proposal',detail:x.title||x.summary||x.status||'draft',at:x.created_at,tone:'tone-warn'}))].sort((a,b)=>String(b.at||'').localeCompare(String(a.at||''))),message:online?'Master node is live and reading its own APIs.':'Master node is unavailable.'};
  }

  async function loadIngest() {
    configure({eyebrow:'Intake boundary node',title:'Ingest Node',description:'The controlled file-intake, classification, person/domain routing, review, staging, and handoff boundary.',href:'/master/ingest',hrefLabel:'Open Ingest',actionLabel:'Scan drop',action:async()=>{await post('/api/ingest/scan',{}); await refresh();}});
    const rows=await settled(['/api/ingest/summary','/api/ingest/jobs?limit=20','/api/ingest/events','/api/ingest/ready?limit=100','/api/ingest/people?limit=5000']);
    const s=value(rows,0), jobs=value(rows,1)?.jobs||[], events=value(rows,2)?.events||[], ready=value(rows,3)?.envelopes||[], people=value(rows,4); const q=s?.queue||{}; const online=Boolean(s);
    return {state:online?'online':'offline',detail:online?`${number(q.jobs_total)} jobs · ${number(q.artifacts_review_required)} review`:'Ingest API unavailable',metrics:[{label:'Jobs',value:number(q.jobs_total)},{label:'Needs review',value:number(q.artifacts_review_required),tone:number(q.artifacts_review_required)?'warn':'ok'},{label:'Ready handoff',value:ready.length,tone:ready.length?'warn':'ok'},{label:'People',value:people?.summary?.people_known??0}],inputs:['Browser uploads','Watched drop folder','Project exports','Manifest hints'],outputs:['Staged artifacts','Person/domain routes','Review queue','Approved handoffs'],facts:[['Mode',s?.mode||'STAGE_ONLY'],['Authoritative writes','disabled'],['Quarantine',number(q.artifacts_quarantine)],['Unassigned',people?.summary?.unassigned_artifacts??0],['Known people',people?.summary?.people_known??0],['Ready handoff',ready.length]],capabilities:[{title:'Upload & scan',detail:'Accept exports without bypassing the ingest pipeline.'},{title:'Classify',detail:'Infer domain, person, confidence, and proposed route.'},{title:'Review',detail:'Approve, reroute, or reject while preserving original classification.'},{title:'Stage-only safety',detail:'No direct writes into destination databases.'}],children:jobs.map(j=>({title:j.source_name||j.id,detail:`${j.source_project||'unknown project'} · ${j.disposition||j.status}`,state:j.status||'JOB',href:jobHref(j.id),tone:j.disposition==='QUARANTINE'?'tone-bad':j.disposition==='REVIEW_REQUIRED'?'tone-warn':'tone-good'})),childrenTitle:'Recent source-job nodes',activity:events.map(e=>({title:e.event_type||'Ingest event',detail:e.artifact_id||e.job_id||'ingest',at:e.created_at,tone:e.event_type==='SCANNER_ERROR'?'tone-bad':''})),message:online?'Ingest node is live. Open any job to follow its artifacts deeper through MSC.':'Ingest node is unavailable.'};
  }

  async function loadJob() {
    if (!entityId) throw new Error('Missing job id');
    const jobPayload=await req(`/api/ingest/jobs/${encodeURIComponent(entityId)}`);
    const job=jobPayload.job;
    if(!job) throw new Error(`Unknown job: ${entityId}`);
    const rows=await settled([`/api/ingest/events?job_id=${encodeURIComponent(entityId)}`,'/api/ingest/deliveries?limit=500','/api/sandbox/receipts?limit=500']);
    const events=value(rows,0)?.events||[];
    const deliveries=(value(rows,1)?.deliveries||[]).filter(x=>x.job_id===entityId);
    const receipts=(value(rows,2)?.receipts||[]).filter(x=>x.job_id===entityId);
    const artifacts=job.artifacts||[];
    const review=artifacts.filter(a=>['REVIEW_REQUIRED','QUARANTINE'].includes(a.disposition)&&a.status==='STAGED').length;
    const approved=artifacts.filter(a=>a.status==='APPROVED').length;
    const failed=job.status==='FAILED';
    const degraded=review>0 || job.disposition==='QUARANTINE';
    configure({eyebrow:'Source job node',title:job.source_name||job.id,description:'One imported source as a traceable node: source identity, staged artifacts, review pressure, delivery attempts, receipts, and event history.',href:'/master/ingest',hrefLabel:'Open Ingest',actionLabel:'Open ingest review',action:async()=>{location.href='/master/ingest';}});
    return {state:failed?'offline':degraded?'degraded':'online',detail:`${artifacts.length} artifacts · ${review} review · ${receipts.length} receipts`,metrics:[{label:'Artifacts',value:artifacts.length},{label:'Needs review',value:review,tone:review?'warn':'ok'},{label:'Approved',value:approved,tone:approved?'ok':''},{label:'Receipts',value:receipts.length,tone:receipts.length?'ok':''}],inputs:[job.source_name||'Source export',job.source_project||'Unknown project',job.source_sha256?`SHA ${job.source_sha256.slice(0,12)}…`:'No source hash'],outputs:['Staged artifact nodes','Review decisions','Delivery attempts','Receipts'],facts:[['Job ID',job.id],['Status',job.status||'—'],['Disposition',job.disposition||'—'],['Project',job.source_project||'—'],['Source bytes',job.size_bytes??'—'],['Created',stamp(job.created_at)],['Updated',stamp(job.updated_at)],['Source SHA-256',job.source_sha256||'—']],capabilities:[{title:'Artifact drill-down',detail:'Open each staged artifact as its own node.'},{title:'Event trace',detail:'Follow classification, staging, review, and delivery events for this source.'},{title:'Receipt correlation',detail:'See which artifacts from this source reached a destination sandbox.'},{title:'Review boundary',detail:'Human decisions remain explicit in the Ingest Control Center.'}],children:artifacts.map(a=>({title:a.relative_path||a.id,detail:`${a.domain||'unclassified'} · ${a.person_ref||'unassigned'} · ${a.disposition||a.status}`,state:a.status||'ARTIFACT',href:artifactHref(a.id),tone:a.status==='REJECTED'?'tone-bad':(['REVIEW_REQUIRED','QUARANTINE'].includes(a.disposition)?'tone-warn':a.status==='APPROVED'?'tone-good':'')})),childrenTitle:'Artifact nodes',activity:[...events.map(e=>({title:e.event_type||'Ingest event',detail:e.artifact_id||e.job_id||'job',at:e.created_at,tone:e.event_type==='SCANNER_ERROR'?'tone-bad':''})),...deliveries.map(d=>({title:`${d.status||'delivery'} · ${d.adapter_id||'adapter'}`,detail:d.receipt_id?`receipt ${d.receipt_id}`:(d.error||d.artifact_id||'handoff'),at:d.finished_at||d.created_at,tone:d.status==='DELIVERED'?'tone-good':d.status==='FAILED'?'tone-bad':'tone-warn'}))].sort((a,b)=>String(b.at||'').localeCompare(String(a.at||''))),message:'This source job is now a first-class drill-down node. Its child artifacts continue the trace.'};
  }

  async function loadAdapters() {
    configure({eyebrow:'Destination boundary node',title:'Destination Adapters',description:'Explicit HTTP handoff lanes between approved ingest promotions and destination-owned APIs.',href:'/master/ingest',hrefLabel:'Open adapters',actionLabel:'Refresh registry',action:async()=>refresh()});
    const rows=await settled(['/api/ingest/adapters','/api/ingest/ready?limit=100','/api/ingest/deliveries?limit=100','/api/sandbox/summary']); const adapters=value(rows,0)?.adapters||[], ready=value(rows,1)?.envelopes||[], deliveries=value(rows,2)?.deliveries||[], sandbox=value(rows,3); const configured=adapters.filter(x=>x.configured).length; const delivered=deliveries.filter(x=>x.status==='DELIVERED').length;
    return {state:configured?'online':'blocked',detail:`${configured}/${adapters.length||5} configured · ${ready.length} ready`,metrics:[{label:'Configured',value:`${configured}/${adapters.length||5}`,tone:configured?'ok':'warn'},{label:'Ready',value:ready.length,tone:ready.length?'warn':'ok'},{label:'Delivered',value:delivered,tone:delivered?'ok':''},{label:'Sandbox receipts',value:sandbox?.receipts_total??0}],inputs:['Approved promotions','Effective route','Effective person','Verified staged bytes'],outputs:['Destination HTTP APIs','Receipts','Delivery ledger','Failure audit'],facts:[['Mode','HTTP_HANDOFF_ONLY'],['Receipt required','yes'],['Hash check','before dispatch'],['Idempotent delivery','yes'],['Authoritative writes','disabled'],['Sandbox mode',sandbox?.mode||'—']],capabilities:[{title:'Validate adapter',detail:'Fail closed when destination configuration or routing is invalid.'},{title:'Dispatch',detail:'Send only an approved promotion with verified bytes.'},{title:'Require receipt',detail:'A 2xx response without a receipt is still failure.'},{title:'Idempotency',detail:'Already-delivered approvals are not sent twice.'}],children:adapters.map(a=>({title:a.title||a.adapter_id,detail:(a.domains||[]).join(' · '),state:a.configured?'READY':'BLOCKED',tone:a.configured?'tone-good':'tone-warn',href:adapterHref(a.adapter_id)})),childrenTitle:'Individual adapter nodes',activity:deliveries.map(d=>({title:`${d.status||'delivery'} · ${d.adapter_id||'adapter'}`,detail:d.receipt_id?`receipt ${d.receipt_id}`:(d.error||d.artifact_id||'handoff'),at:d.finished_at||d.created_at,tone:d.status==='DELIVERED'?'tone-good':d.status==='FAILED'?'tone-bad':'tone-warn'})),message:'Each adapter below is independently inspectable.'};
  }

  async function loadAdapter() {
    const rows=await settled(['/api/ingest/adapters','/api/ingest/ready?limit=500','/api/ingest/deliveries?limit=500',`/api/sandbox/receipts?limit=500&adapter_id=${encodeURIComponent(adapterId)}`]); const adapters=value(rows,0)?.adapters||[]; const a=adapters.find(x=>x.adapter_id===adapterId); if(!a) throw new Error(`Unknown adapter: ${adapterId||'missing'}`); const ready=(value(rows,1)?.envelopes||[]).filter(x=>x.adapter?.adapter_id===adapterId); const deliveries=(value(rows,2)?.deliveries||[]).filter(x=>x.adapter_id===adapterId); const receipts=value(rows,3)?.receipts||[];
    configure({eyebrow:'Individual destination node',title:a.title||a.adapter_id,description:a.description||'Destination handoff adapter.',href:'/master/ingest',hrefLabel:'Open Ingest',actionLabel:'Refresh adapter',action:async()=>refresh()});
    return {state:a.configured?'online':'blocked',detail:a.configured?'Configured and eligible for validated dispatch':'Endpoint not configured',metrics:[{label:'State',value:a.configured?'READY':'BLOCKED',tone:a.configured?'ok':'warn'},{label:'Ready items',value:ready.length},{label:'Deliveries',value:deliveries.length},{label:'Receipts',value:receipts.length,tone:receipts.length?'ok':''}],inputs:['Approved promotion',...(a.domains||[]).map(x=>`${x} domain`)],outputs:['Destination endpoint','Receipt ledger','Audit event'],facts:[['Adapter ID',a.adapter_id],['Environment',a.env_var],['Endpoint',a.endpoint||'not configured'],['Mode',a.mode||'—'],['Domains',(a.domains||[]).join(', ')||'—'],['Route prefixes',(a.route_prefixes||[]).join(', ')||'—']],capabilities:[{title:'Route match',detail:'Accept only known domain/route combinations.'},{title:'Validation',detail:'Check approval, person attribution, route, and endpoint.'},{title:'Receipt contract',detail:'Delivery completes only when destination returns an ID.'}],children:[...ready.slice(0,12).map(x=>({title:x.artifact?.relative_path||x.artifact_id,detail:`${x.approval?.effective_person_ref||'unassigned'} · ${x.approval?.effective_route||'no route'}`,state:'READY',href:artifactHref(x.artifact_id),tone:'tone-warn'})),...receipts.slice(0,8).map(r=>({title:`Receipt ${r.receipt_id}`,detail:`${r.person_ref||'unassigned'} · ${r.route||r.artifact_id}`,state:'RECEIPT',href:receiptHref(r.receipt_id),tone:'tone-good'}))],childrenTitle:'Ready artifacts & receipt nodes',activity:[...deliveries.map(d=>({title:d.status||'delivery',detail:d.receipt_id?`receipt ${d.receipt_id}`:(d.error||d.artifact_id),at:d.finished_at||d.created_at,tone:d.status==='DELIVERED'?'tone-good':d.status==='FAILED'?'tone-bad':'tone-warn'})),...receipts.map(r=>({title:'Sandbox receipt',detail:`${r.person_ref||'unassigned'} · ${r.route||r.artifact_id}`,at:r.received_at,tone:'tone-good'}))].sort((x,y)=>String(y.at||'').localeCompare(String(x.at||''))),message:`Individual adapter node loaded: ${a.adapter_id}.`};
  }

  async function loadArtifact() {
    if(!entityId) throw new Error('Missing artifact id');
    const artifact=(await req(`/api/ingest/artifacts/${encodeURIComponent(entityId)}`)).artifact;
    if(!artifact) throw new Error(`Unknown artifact: ${entityId}`);
    const rows=await settled([`/api/ingest/artifacts/${encodeURIComponent(entityId)}/decisions`,`/api/ingest/deliveries?artifact_id=${encodeURIComponent(entityId)}&limit=100`,'/api/ingest/ready?limit=500','/api/sandbox/receipts?limit=500']);
    const decisions=value(rows,0)?.decisions||[];
    const deliveries=value(rows,1)?.deliveries||[];
    const promotion=(value(rows,2)?.envelopes||[]).find(x=>x.artifact_id===entityId)||null;
    const receipts=(value(rows,3)?.receipts||[]).filter(x=>x.artifact_id===entityId);
    const effectivePerson=artifact.effective_person_ref ?? artifact.latest_decision?.person_ref ?? artifact.person_ref ?? null;
    const effectiveRoute=artifact.effective_route || artifact.latest_decision?.route || artifact.proposed_route || '—';
    const needsReview=artifact.status==='STAGED' && ['REVIEW_REQUIRED','QUARANTINE'].includes(artifact.disposition);
    const delivered=receipts.length>0 || deliveries.some(x=>x.status==='DELIVERED');
    const stateName=artifact.status==='REJECTED'?'offline':needsReview?'degraded':'online';
    let actionLabel='Open ingest review'; let action=async()=>{location.href='/master/ingest';};
    if(delivered && receipts[0]) { actionLabel='Open receipt'; action=async()=>{location.href=receiptHref(receipts[0].receipt_id);}; }
    else if(artifact.status==='APPROVED' && promotion) { actionLabel='Validate handoff'; action=async()=>{await post(`/api/ingest/promotions/${encodeURIComponent(entityId)}/validate`,{}); await refresh();}; }
    configure({eyebrow:'Artifact node',title:artifact.relative_path||artifact.id,description:'One staged artifact as a complete lineage node: classification, person attribution, review decisions, effective route, delivery attempts, and destination receipts.',href:'/master/ingest',hrefLabel:'Open Ingest',actionLabel,action});
    const adapter=promotion?.adapter;
    const children=[{title:`Source job ${artifact.job_id}`,detail:'Open the source export that produced this artifact.',state:'JOB',href:jobHref(artifact.job_id)}];
    if(effectivePerson) children.push({title:`Person ${effectivePerson}`,detail:'Open the effective routing identity.',state:'PERSON',href:personHref(effectivePerson),tone:needsReview?'tone-warn':'tone-good'});
    if(adapter?.adapter_id) children.push({title:adapter.title||adapter.adapter_id,detail:effectiveRoute,state:adapter.configured?'READY':'BLOCKED',href:adapterHref(adapter.adapter_id),tone:adapter.configured?'tone-good':'tone-warn'});
    for(const r of receipts.slice(0,5)) children.push({title:`Receipt ${r.receipt_id}`,detail:`${r.adapter_id} · ${r.route}`,state:'DELIVERED',href:receiptHref(r.receipt_id),tone:'tone-good'});
    return {state:stateName,detail:`${artifact.domain||'unclassified'} · ${artifact.status||'unknown'} · ${effectivePerson||'unassigned'}`,metrics:[{label:'Status',value:artifact.status||'—',tone:artifact.status==='APPROVED'?'ok':needsReview?'warn':''},{label:'Decisions',value:decisions.length},{label:'Deliveries',value:deliveries.length},{label:'Receipts',value:receipts.length,tone:receipts.length?'ok':''}],inputs:[`Job ${artifact.job_id}`,artifact.relative_path||artifact.id,`SHA ${String(artifact.sha256||'').slice(0,12)}…`],outputs:[effectiveRoute,adapter?.title||'Awaiting adapter',receipts.length?`${receipts.length} receipt(s)`:'No receipt yet'],facts:[['Artifact ID',artifact.id],['Job ID',artifact.job_id],['Domain',artifact.domain||'—'],['Type',artifact.artifact_type||'—'],['Classification person',artifact.person_ref||'unassigned'],['Effective person',effectivePerson||'unassigned'],['Confidence',artifact.confidence??'—'],['Disposition',artifact.disposition||'—'],['Proposed route',artifact.proposed_route||'—'],['Effective route',effectiveRoute],['Bytes',artifact.size_bytes??'—'],['SHA-256',artifact.sha256||'—']],capabilities:[{title:'Classification trace',detail:'Preserve the original domain, person, confidence, reason, and proposed route.'},{title:'Review history',detail:'Show every explicit reroute, approval, or rejection without erasing the classifier output.'},{title:'Handoff validation',detail:'Approved artifacts can validate their destination contract before dispatch.'},{title:'Receipt lineage',detail:'Delivered artifacts link directly to the receipt that proves arrival.'}],children,childrenTitle:'Lineage neighbors',activity:[...decisions.map(d=>({title:`Decision · ${d.action||'recorded'}`,detail:`${d.person_ref||effectivePerson||'unassigned'} · ${d.route||effectiveRoute}`,at:d.created_at,tone:d.action==='REJECT'?'tone-bad':d.action==='APPROVE'?'tone-good':'tone-warn'})),...deliveries.map(d=>({title:`${d.status||'delivery'} · ${d.adapter_id||'adapter'}`,detail:d.receipt_id?`receipt ${d.receipt_id}`:(d.error||'handoff attempt'),at:d.finished_at||d.created_at,tone:d.status==='DELIVERED'?'tone-good':d.status==='FAILED'?'tone-bad':'tone-warn'})),...receipts.map(r=>({title:'Destination receipt',detail:r.receipt_id,at:r.received_at,tone:'tone-good'}))].sort((a,b)=>String(b.at||'').localeCompare(String(a.at||''))),message:'Artifact node loaded. This is the smallest independently traceable data unit in the current ingest flow.'};
  }

  async function loadSandbox() {
    configure({eyebrow:'Receipt proving node',title:'Handoff Lab',description:'Non-authoritative destination sandbox for proving the complete HTTP delivery and receipt contract.',href:'/master/handoff-lab',hrefLabel:'Open Handoff Lab',actionLabel:'Refresh receipts',action:async()=>refresh()});
    const rows=await settled(['/api/sandbox/summary','/api/sandbox/receipts?limit=100']); const s=value(rows,0), receipts=value(rows,1)?.receipts||[]; const by=s?.by_adapter||{};
    return {state:s?'online':'offline',detail:s?`${s.receipts_total||0} receipts · non-authoritative`:'Sandbox unavailable',metrics:[{label:'Receipts',value:s?.receipts_total??0},{label:'People seen',value:s?.people_seen??0},{label:'Adapters seen',value:Object.keys(by).length},{label:'Writes',value:'NON-AUTH',tone:'ok'}],inputs:['MSC delivery envelopes','Base64 artifact bytes','Idempotency keys','Adapter identity'],outputs:['Validated receipt','Metadata ledger','Hash confirmation'],facts:[['Mode',s?.mode||'—'],['Authoritative writes',String(s?.authoritative_writes??false)],['Stored bytes','none'],['Idempotency','enforced'],['Hash verification','required'],['Adapter lanes',Object.entries(by).map(([k,v])=>`${k}:${v}`).join(' · ')||'none']],capabilities:[{title:'Validate payload',detail:'Reject mismatched adapter, route, hash, size, or person requirements.'},{title:'Issue receipt',detail:'Return a real receipt ID without becoming the real destination.'},{title:'Deduplicate',detail:'Repeated idempotency keys return the original receipt.'},{title:'Receipt drill-down',detail:'Open each receipt as its own lineage node.'}],children:receipts.slice(0,24).map(r=>({title:`Receipt ${r.receipt_id}`,detail:`${r.adapter_id} · ${r.person_ref||'unassigned'} · ${r.route||r.artifact_id}`,state:'RECEIPT',href:receiptHref(r.receipt_id),tone:'tone-good'})),childrenTitle:'Recent receipt nodes',activity:receipts.map(r=>({title:`Receipt · ${r.adapter_id}`,detail:`${r.person_ref||'unassigned'} · ${r.route||r.artifact_id}`,at:r.received_at,tone:'tone-good'})),message:s?'Handoff Lab is live. Open a receipt to trace back to its artifact, job, person, and adapter.':'Handoff Lab is unavailable.'};
  }

  async function loadReceipt() {
    if(!entityId) throw new Error('Missing receipt id');
    const payload=await req(`/api/sandbox/receipts/${encodeURIComponent(entityId)}`);
    const receipt=payload.receipt;
    if(!receipt) throw new Error(`Unknown receipt: ${entityId}`);
    const urls=[];
    if(receipt.artifact_id) urls.push(`/api/ingest/artifacts/${encodeURIComponent(receipt.artifact_id)}`); else urls.push('/api/ingest/summary');
    if(receipt.job_id) urls.push(`/api/ingest/jobs/${encodeURIComponent(receipt.job_id)}`); else urls.push('/api/ingest/summary');
    urls.push('/api/ingest/adapters');
    urls.push(`/api/ingest/deliveries?artifact_id=${encodeURIComponent(receipt.artifact_id||'')}&limit=100`);
    const rows=await settled(urls);
    const artifact=value(rows,0)?.artifact||null;
    const job=value(rows,1)?.job||null;
    const adapters=value(rows,2)?.adapters||[];
    const adapter=adapters.find(x=>x.adapter_id===receipt.adapter_id)||null;
    const deliveries=value(rows,3)?.deliveries||[];
    configure({eyebrow:'Receipt node',title:`Receipt ${receipt.receipt_id}`,description:'The proof-of-arrival node for one validated handoff. It links the receiving adapter back to the exact artifact, source job, person route, content hash, and decision.',href:'/master/handoff-lab',hrefLabel:'Open Handoff Lab',actionLabel:artifact?'Open artifact':'Refresh receipt',action:artifact?async()=>{location.href=artifactHref(artifact.id);}:async()=>refresh()});
    const children=[];
    if(artifact) children.push({title:artifact.relative_path||artifact.id,detail:`${artifact.domain||receipt.domain} · ${artifact.status||'artifact'}`,state:'ARTIFACT',href:artifactHref(artifact.id),tone:'tone-good'});
    if(job) children.push({title:job.source_name||job.id,detail:job.source_project||'source job',state:'JOB',href:jobHref(job.id)});
    if(receipt.person_ref) children.push({title:`Person ${receipt.person_ref}`,detail:receipt.route||'effective route',state:'PERSON',href:personHref(receipt.person_ref),tone:'tone-good'});
    if(adapter) children.push({title:adapter.title||adapter.adapter_id,detail:adapter.description||receipt.adapter_id,state:'ADAPTER',href:adapterHref(adapter.adapter_id),tone:adapter.configured?'tone-good':'tone-warn'});
    return {state:'online',detail:`${receipt.adapter_id} · ${receipt.person_ref||'unassigned'} · verified`,metrics:[{label:'State',value:'DELIVERED',tone:'ok'},{label:'Bytes',value:receipt.size_bytes??0},{label:'Domain',value:receipt.domain||'—'},{label:'Attempts',value:deliveries.length}],inputs:[receipt.artifact_id?`Artifact ${receipt.artifact_id}`:'Artifact unknown',receipt.content_sha256?`SHA ${receipt.content_sha256.slice(0,12)}…`:'No hash',receipt.route||'No route'],outputs:['Receipt metadata','Idempotent proof','Lineage back-links'],facts:[['Receipt ID',receipt.receipt_id],['Adapter',receipt.adapter_id],['Person',receipt.person_ref||'unassigned'],['Domain',receipt.domain||'—'],['Route',receipt.route||'—'],['Artifact ID',receipt.artifact_id||'—'],['Job ID',receipt.job_id||'—'],['Decision ID',receipt.decision_id||'—'],['Source',receipt.source_name||'—'],['Project',receipt.source_project||'—'],['SHA-256',receipt.content_sha256||'—'],['Received',stamp(receipt.received_at)],['Idempotency key',receipt.idempotency_key||'—']],capabilities:[{title:'Proof of arrival',detail:'This receipt exists only after the sandbox validated the delivery envelope and bytes.'},{title:'Hash correlation',detail:'The recorded SHA-256 ties the receipt to the exact delivered content.'},{title:'Idempotency proof',detail:'The same delivery key resolves to this receipt instead of duplicating data.'},{title:'Metadata-only storage',detail:'The sandbox does not persist the delivered artifact bytes.'}],children,childrenTitle:'Lineage back-links',activity:deliveries.map(d=>({title:`${d.status||'delivery'} · ${d.adapter_id||receipt.adapter_id}`,detail:d.receipt_id||d.error||d.attempt_id||'attempt',at:d.finished_at||d.created_at,tone:d.status==='DELIVERED'?'tone-good':d.status==='FAILED'?'tone-bad':'tone-warn'})),message:'Receipt node loaded. You can walk backward from proof-of-arrival to the artifact, source job, person, and adapter.'};
  }

  async function loadPeople() {
    configure({eyebrow:'Routing identity node',title:'Person Routing',description:'A metadata-only view of who staged material belongs to, where it is headed, and what still needs human review.',href:'/master/people',hrefLabel:'Open People',actionLabel:'Refresh routes',action:async()=>refresh()});
    const rows=await settled(['/api/ingest/people?limit=5000','/api/sandbox/receipts?limit=500']); const p=value(rows,0), receipts=value(rows,1)?.receipts||[]; const people=p?.people||[], s=p?.summary||{};
    return {state:p?'online':'offline',detail:p?`${s.people_known||0} people · ${s.review_required||0} review`:'Routing metadata unavailable',metrics:[{label:'People',value:s.people_known||0},{label:'Artifacts',value:s.artifacts_total||0},{label:'Unassigned',value:s.unassigned_artifacts||0,tone:s.unassigned_artifacts?'warn':'ok'},{label:'Review',value:s.review_required||0,tone:s.review_required?'warn':'ok'}],inputs:['Classification person','Review overrides','Staged routes'],outputs:['Effective person','Effective route','Manifest hints'],facts:[['Mode',p?.mode||'—'],['Authoritative writes','disabled'],['Receipts observed',receipts.length],['Unassigned',s.unassigned_artifacts||0]],capabilities:[{title:'Group staged data',detail:'Organize ingest metadata by effective person reference.'},{title:'Show reroutes',detail:'Human decisions change effective routing without erasing classification.'},{title:'Surface unassigned',detail:'Unknown attribution remains visible instead of guessed.'}],children:people.map(x=>({title:x.label,detail:`${x.artifact_count} artifacts · ${x.review_required} review`,state:x.review_required?'REVIEW':'CLEAR',tone:x.review_required?'tone-warn':'tone-good',href:personHref(x.person_ref||'unassigned')})),childrenTitle:'Individual person nodes',activity:receipts.slice(0,20).map(r=>({title:`Receipt · ${r.person_ref||'unassigned'}`,detail:`${r.adapter_id} · ${r.route||r.artifact_id}`,at:r.received_at,tone:'tone-good'})),message:'Each discovered person is independently inspectable.'};
  }

  async function loadPerson() {
    const rows=await settled(['/api/ingest/people?limit=5000','/api/sandbox/receipts?limit=500']); const p=value(rows,0), all=value(rows,1)?.receipts||[]; const key=personRef==='unassigned'?null:personRef; const person=(p?.people||[]).find(x=>(x.person_ref||null)===key); if(!person) throw new Error(`Unknown person: ${personRef||'missing'}`); const receipts=all.filter(x=>(x.person_ref||null)===key);
    configure({eyebrow:'Individual routing identity',title:person.label,description:'Person-scoped routing metadata, staged domains, effective destinations, review pressure, and sandbox receipts.',href:'/master/people',hrefLabel:'Open Person Routing',actionLabel:'Open ingest review',action:async()=>{location.href='/master/ingest';}});
    const domains=Object.entries(person.domains||{}); return {state:person.review_required?'degraded':'online',detail:`${person.artifact_count} artifacts · ${person.review_required} review`,metrics:[{label:'Artifacts',value:person.artifact_count},{label:'Jobs',value:person.job_count},{label:'Needs review',value:person.review_required,tone:person.review_required?'warn':'ok'},{label:'Receipts',value:receipts.length,tone:receipts.length?'ok':''}],inputs:['Classified artifacts','Human reroutes','Project exports'],outputs:['Person Store lane','Growth lane','Knowledge lane','Calibration candidates'],facts:[['Person ref',person.person_ref||'unassigned'],['Approved',person.approved],['Rejected',person.rejected],['Latest activity',stamp(person.latest_at)],['Domains',domains.map(([k,v])=>`${k}:${v}`).join(' · ')||'—']],capabilities:[{title:'Inspect routes',detail:'See each staged artifact and its effective destination.'},{title:'Review pressure',detail:'Highlight unresolved or quarantined material.'},{title:'Receipt trace',detail:'Correlate sandbox deliveries back to this identity.'}],children:[...(person.routes||[]).map(r=>({title:r.relative_path,detail:`${r.domain} · ${r.effective_route}`,state:r.needs_review?'REVIEW':r.status,tone:r.needs_review?'tone-warn':r.status==='APPROVED'?'tone-good':'',href:artifactHref(r.artifact_id)})),...receipts.slice(0,8).map(r=>({title:`Receipt ${r.receipt_id}`,detail:`${r.adapter_id} · ${r.route}`,state:'RECEIPT',href:receiptHref(r.receipt_id),tone:'tone-good'}))],childrenTitle:'Artifacts & receipts',activity:receipts.map(r=>({title:`Receipt · ${r.adapter_id}`,detail:r.route||r.artifact_id,at:r.received_at,tone:'tone-good'})),message:'This person node is routing metadata only; no authoritative person database is opened.'};
  }

  async function loadConnector() {
    configure({eyebrow:'Edge node',title:'Node Connector',description:'Remote-node connectivity layer. This node remains intentionally paused while its persistence ownership issue is deferred.',href:'/master/dashboard',hrefLabel:'Back to Dashboard',actionLabel:'Paused — no probe',action:null});
    return {state:'paused',detail:'Intentionally parked; no connector API probes or mutations',metrics:[{label:'State',value:'PAUSED',tone:'warn'},{label:'API probes',value:'0'},{label:'Mutations',value:'0'},{label:'Repair',value:'DEFERRED',tone:'warn'}],inputs:['Future node registration','Future heartbeat','Future commands'],outputs:['Future node state','Future action receipts','Future audit events'],facts:[['Known issue','SQLite volume write ownership'],['Probe policy','disabled'],['Mutation policy','disabled'],['Dashboard behavior','static paused state']],capabilities:[{title:'Planned registration',detail:'Node identity, capabilities, and lifecycle.'},{title:'Planned heartbeat',detail:'Online/offline/degraded state derived from real node contact.'},{title:'Planned actions',detail:'Safe command envelope with queued/running/succeeded/failed states.'}],children:[],childrenTitle:'Remote nodes',activity:[],message:'Connector remains frozen exactly as requested. The inspector does not contact it.'};
  }

  async function refresh() {
    $('message').textContent='Refreshing node…';
    try {
      let model;
      if(node==='master') model=await loadMaster();
      else if(node==='ingest') model=await loadIngest();
      else if(node==='job') model=await loadJob();
      else if(node==='adapters') model=await loadAdapters();
      else if(node==='adapter') model=await loadAdapter();
      else if(node==='artifact') model=await loadArtifact();
      else if(node==='sandbox'||node==='handoff') model=await loadSandbox();
      else if(node==='receipt') model=await loadReceipt();
      else if(node==='people') model=await loadPeople();
      else if(node==='person') model=await loadPerson();
      else if(node==='connector') model=await loadConnector();
      else throw new Error(`Unknown node: ${node}`);
      render(model);
    } catch (error) {
      $('node-status').textContent='DEGRADED'; $('node-status').dataset.state='degraded';
      $('message').textContent=`Node load failed: ${error.message}`;
    }
  }
  function toggleAuto(){ if(autoTimer){clearInterval(autoTimer);autoTimer=null;$('auto').textContent='Auto refresh: off';return;} autoTimer=setInterval(()=>refresh(),15000);$('auto').textContent='Auto refresh: 15s'; }
  $('refresh').addEventListener('click',refresh);
  $('auto').addEventListener('click',toggleAuto);
  $('primary-action').addEventListener('click',async()=>{ if(!actionHandler)return; $('message').textContent='Running node action…'; try{await actionHandler();}catch(e){$('message').textContent=`Action failed: ${e.message}`;} });
  refresh();
})();
