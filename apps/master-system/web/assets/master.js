const app=document.getElementById('app');
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function get(p){const r=await fetch(p,{cache:'no-store'});if(!r.ok)throw Error(await r.text());return r.json()}
async function post(p,b){const r=await fetch(p,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});const j=await r.json();if(!r.ok)throw Error(j.error||'request failed');return j}
const path=location.pathname.replace(/\/$/,'')||'/master';
const titles={'/master':'Command Center','/master/dashboard':'Dashboard','/master/control':'Control','/master/dev':'Dev Console','/master/dev/focus':'Focus','/master/dev/blockers':'Blockers','/master/dev/bugs':'Bugs','/master/dev/cycles':'Cycles','/master/dev/evidence':'Evidence','/master/dev/deferred':'Deferred','/master/dev/modules':'Modules','/master/dev/prompts':'Prompts','/master/dev/migrations':'Migrations','/master/ai':'AI','/master/ai/proposals':'AI Proposals','/master/ai/review-queue':'AI Review Queue','/master/ai/approval-gate':'AI Approval Gate','/master/ai/memory':'AI Memory','/master/lab':'AI Lab','/master/lab/results':'Lab Results','/master/lab/tests':'Lab Tests','/master/lab/visualizer':'Lab Visualizer','/master/apps':'Apps','/master/environments':'Environments','/master/backups':'Backups','/master/restores':'Restores','/master/audit':'Audit','/master/settings':'Settings','/master/local-model':'Local Model','/master/releases':'Releases','/master/updates':'Updates'};
const nav=['/master','/master/dev','/master/ai','/master/lab','/master/apps','/master/audit','/master/settings'];
function shell(content){app.innerHTML=`<main class="shell"><header class="top"><a class="brand" href="/master">MASTER SYSTEM<small>Market Manager Platform · private owner command center</small></a><span class="pill" id="status">loading…</span></header><nav class="mainnav">${nav.map(n=>`<a class="${path===n?'active':''}" href="${n}">${esc(titles[n])}</a>`).join('')}</nav>${content}<footer>Docker/local runtime · SQLite state · explicit owner gates · no arbitrary execution</footer></main>`}
function cards(s){return `<section class="grid">${[['Runtime',s.runtime],['Version',s.current_version],['Slice',s.current_slice],['Routes',s.route_count],['Contracts',s.contract_count],['DNT',s.do_not_touch_count],['Open tasks',s.tasks],['AI',s.ai_mode]].map(x=>`<div class="card"><span class="label">${x[0]}</span><b class="value">${esc(x[1])}</b></div>`).join('')}</section>`}
async function home(){shell(`<section class="hero"><span class="label">Live system</span><h1>Run the system.<br>See what is real.</h1><p>The former documentation/scaffold is now a working local control plane. State is persisted, routes are real, docs/contracts are inspectable, proposals and decisions are recorded, and dangerous execution remains gated.</p><div class="actions"><button class="btn primary" onclick="refresh()">Refresh</button><a class="btn" href="/master/dev">Open Dev Console</a><a class="btn" href="/master/ai">Open AI</a></div></section><div id="metrics"></div><section class="two section"><div class="card"><h2>Live route registry</h2><div id="routes" class="nav"></div></div><div class="card"><h2>Safety boundary</h2><div class="notice">Read project state, create plans, record owner decisions, create local backups, and inspect evidence. Shell execution, deployment, Git push/tag, model calls, generated-code execution and self-approval are disabled.</div></div></section><section class="two section"><div class="card"><h2>Owner decision</h2><div class="form"><input id="dt" placeholder="Target"><textarea id="dn" placeholder="Note"></textarea><div class="actions"><button class="btn primary" onclick="decide('approve')">Approve</button><button class="btn" onclick="decide('defer')">Defer</button><button class="btn danger" onclick="decide('reject')">Reject</button></div></div></div><div class="card"><h2>Proposal</h2><div class="form"><input id="pt" placeholder="Title"><textarea id="ps" placeholder="What should change and why?"></textarea><button class="btn primary" onclick="proposal()">Save draft</button></div></div></section><section class="section card"><h2>Recent audit</h2><div id="audit" class="list"></div></section>`); await refresh()}
async function refresh(){try{const [s,r,d]=await Promise.all([get('/api/master/status'),get('/api/master/routes'),get('/api/master/decisions')]);document.getElementById('status').textContent='ONLINE · SAFE';document.getElementById('metrics').innerHTML=cards(s);document.getElementById('routes').innerHTML=r.items.map(x=>`<a href="${x.route}"><b>${esc(x.route)}</b><span>${esc(x.title)}</span></a>`).join('');document.getElementById('audit').innerHTML=d.items.length?d.items.slice(0,10).map(x=>`<div class="item"><strong>${esc(x.action)} · ${esc(x.target)}</strong><span>${esc(x.created_at)} ${esc(x.note)}</span></div>`).join(''):'<div class="notice">No decisions recorded.</div>'}catch(e){document.getElementById('status').textContent='OFFLINE';console.error(e)}}
async function decide(action){const target=document.getElementById('dt').value.trim();if(!target)return alert('Target required');await post('/api/master/decisions',{action,target,note:document.getElementById('dn').value.trim()});document.getElementById('dn').value='';await refresh()}
async function proposal(){const title=document.getElementById('pt').value.trim(),summary=document.getElementById('ps').value.trim();if(!title||!summary)return alert('Title and summary required');await post('/api/master/proposals',{title,summary});document.getElementById('pt').value='';document.getElementById('ps').value='';alert('Draft saved');}
async function sectionPage(){
  shell(`<section class="hero"><span class="label">${esc(titles[path]||'Master')}</span><h1>${esc(titles[path]||'Master')}</h1><p>Functional route backed by the Master System API and persistent local state.</p></section><section class="card section"><div id="content">Loading…</div></section>`);
  const c=document.getElementById('content');
  try {
    if(path.includes('/proposals')||path==='/master/ai'){
      const x=await get('/api/master/ai');
      c.innerHTML=`<h2>AI boundary</h2><p><b>${esc(x.flow||'Local proposal workflow')}</b></p><p>Mode: ${esc(x.mode)}. Execution enabled: <b>${x.execution_enabled}</b>.</p><h3>Proposals</h3>${(x.proposals||[]).map(p=>`<div class="item"><strong>${esc(p.title)}</strong><span>${esc(p.status)} · ${esc(p.summary)}</span></div>`).join('')||'<div class="notice">No proposals yet.</div>'}`;
    } else if(path==='/master/apps'||path==='/master/dev/modules'){
      const x=await get('/api/master/routes');
      c.innerHTML=`<h2>${x.count} live routes</h2><div class="table">${x.items.map(r=>`<div class="item"><strong><a href="${r.route}">${esc(r.route)}</a></strong><span>${esc(r.title)} · ${esc(r.status)} · contract=${r.contract}</span></div>`).join('')||'<div class="notice">No route index files were found yet. Contracts are still available through the API.</div>'}</div>`;
    } else if(path==='/master/audit'){
      const [d,p,t]=await Promise.all([get('/api/master/decisions'),get('/api/master/proposals'),get('/api/master/tasks')]);
      const items=[...(d.items||[]),...(p.items||[]),...(t.items||[])].sort((a,b)=>String(b.created_at||'').localeCompare(String(a.created_at||'')));
      c.innerHTML=`<h2>Audit</h2>${items.map(x=>`<div class="item"><strong>${esc(x.action||x.title||x.status||'event')}</strong><span>${esc(x.created_at||'')} · ${esc(x.target||x.summary||x.area||'')}</span></div>`).join('')||'<div class="notice">No audit activity yet.</div>'}`;
    } else if(path==='/master/backups'){
      c.innerHTML=`<h2>Local backups</h2><p>Creates a copy of the persistent SQLite state into the runtime backup directory.</p><button class="btn primary" onclick="backup()">Create backup</button><div id="result"></div>`;
    } else if(path==='/master/dev'){
      const [s,t]=await Promise.all([get('/api/master/status'),get('/api/master/tasks')]);
      c.innerHTML=`${cards(s)}<h2>Work queue</h2><div class="form"><input id="tt" placeholder="Task title"><input id="ta" placeholder="Area"><button class="btn primary" onclick="task()">Add task</button></div><div class="list">${(t.items||[]).map(x=>`<div class="item"><strong>${esc(x.title)}</strong><span>${esc(x.status)} · ${esc(x.priority)} · ${esc(x.area)}</span></div>`).join('')||'<div class="notice">No tasks.</div>'}</div>`;
    } else if(path==='/master/settings'){
      const x=await get('/api/master/settings');
      c.innerHTML=`<pre>${esc(JSON.stringify(x,null,2))}</pre>`;
    } else if(path.includes('/docs')||path==='/master/dev/evidence'){
      const x=await get('/api/master/docs');
      c.innerHTML=`<h2>${x.count} documentation files</h2>${(x.items||[]).map(f=>`<div class="item"><strong>${esc(f.path)}</strong><span>${f.size} bytes</span></div>`).join('')||'<div class="notice">No documentation files found.</div>'}`;
    } else {
      const [s,d,a]=await Promise.all([get('/api/master/status'),get('/api/master/dnt'),get('/api/master/ai')]);
      c.innerHTML=`${cards(s)}<h2>Protected areas</h2>${(d.initial_entries||[]).map(x=>`<div class="item"><strong>${esc(x.title)}</strong><span>${esc(x.reason)}</span></div>`).join('')||'<div class="notice">No protected-area entries loaded.</div>'}<h2>AI</h2><div class="notice">${esc(a.flow||'Proposal-only')}<br>Proposal-only.</div>`;
    }
  } catch(e) {
    c.innerHTML=`<div class="notice"><strong>Master route error</strong><br>${esc(e.message||String(e))}</div>`;
    console.error(e);
  }
  document.getElementById('status').textContent='ONLINE · SAFE';
}
async function task(){const title=document.getElementById('tt').value.trim();if(!title)return;await post('/api/master/tasks',{title,area:document.getElementById('ta').value.trim()||'general'});await sectionPage()}
async function backup(){const x=await post('/api/master/backup',{});document.getElementById('result').innerHTML=`<div class="notice">Backup created: ${esc(x.backup)} (${x.size} bytes)</div>`}
window.addEventListener('DOMContentLoaded',()=>path==='/master'?home():sectionPage());
