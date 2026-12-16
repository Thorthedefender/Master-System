(() => {
  const $ = id => document.getElementById(id);
  const esc = x => String(x ?? '—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  async function req(url, options={}) {
    const r=await fetch(url,{cache:'no-store',...options});
    let j={}; try{j=await r.json()}catch(_){}
    if(!r.ok)throw new Error(j.detail||j.error||`${r.status} ${r.statusText}`);
    return j;
  }
  const post=(url,body={})=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const item=(title,text,klass='')=>`<div class="item"><strong class="${klass}">${esc(title)}</strong><span>${esc(text)}</span></div>`;

  function ensureUpdateSurface(){
    const nav=document.querySelector('.mainnav');
    if(nav&&!nav.querySelector('a[href="/master/updates"]')){
      const audit=nav.querySelector('a[href="/master/audit"]');
      const a=document.createElement('a'); a.href='/master/updates'; a.textContent='Updates'; nav.insertBefore(a,audit||null);
    }
    const metrics=document.querySelector('.system-grid');
    if(metrics&&!$('update-state')){
      metrics.insertAdjacentHTML('beforeend','<a class="card" href="/master/updates" style="text-decoration:none;color:inherit"><div class="label">Updater</div><div class="value" id="update-state">—</div><div class="micro" id="update-detail">push + pull safety net</div></a>');
    }
    const quick=document.querySelector('.nav');
    if(quick&&!quick.querySelector('a[href="/master/updates"]')) quick.insertAdjacentHTML('beforeend','<a href="/master/updates"><b>Update Center</b><span>Push · pull safety net · rollback</span></a>');
  }

  async function refresh(){
    $('message').textContent='Refreshing system state…';
    const [master,health,ingest,adapters,ready,updates]=await Promise.allSettled([
      req('/api/master/status'),req('/api/master/health'),req('/api/ingest/summary'),req('/api/ingest/adapters'),req('/api/ingest/ready?limit=100'),req('/api/update/status')
    ]);
    const m=master.status==='fulfilled'?master.value:null;
    const h=health.status==='fulfilled'?health.value:null;
    const i=ingest.status==='fulfilled'?ingest.value:null;
    const a=adapters.status==='fulfilled'?(adapters.value.adapters||[]):[];
    const r=ready.status==='fulfilled'?(ready.value.envelopes||[]):[];
    const u=updates.status==='fulfilled'?updates.value:null;

    $('master-state').textContent=m?'ONLINE':'OFFLINE'; $('master-state').className=`value ${m?'status-good':'status-bad'}`;
    $('ingest-state').textContent=i?'ONLINE':'OFFLINE'; $('ingest-state').className=`value ${i?'status-good':'status-warn'}`;
    $('review-count').textContent=i?.queue?.artifacts_active_review_required ?? i?.queue?.artifacts_review_required ?? 0;
    $('adapter-count').textContent=`${a.filter(x=>x.configured).length}/${a.length || 5}`;
    if($('update-state')){
      const state=u?.status||'NOT CONNECTED';
      $('update-state').textContent=state.replaceAll('_',' ');
      $('update-state').className=`value ${state==='CURRENT'?'status-good':(['ERROR','DIVERGED','BLOCKED_DIRTY'].includes(state)?'status-bad':'status-warn')}`;
      $('update-detail').textContent=u?.state_connected?`approved ${(u.runtime?.approved_sha||'—').slice(0,12)}`:'host telemetry not connected';
    }
    $('overall').textContent=m && i?'ONLINE · SAFE':m?'MASTER ONLINE · INGEST DEGRADED':'DEGRADED';
    $('overall').className=`pill ${m&&i?'good':'warn'}`;

    $('master-detail').innerHTML=m?[
      item('Version',m.current_version||'—'),item('Slice',m.current_slice||'—'),item('Safe mode',String(m.safe_mode)),item('Health',h?.overall||h?.run?.status||m.health?.status||'unknown')
    ].join(''):item('Unavailable',master.reason?.message||'Master status endpoint failed','status-bad');

    $('ingest-detail').innerHTML=i?[
      item('Mode',i.mode||'STAGE_ONLY'),item('Jobs',String(i.queue?.jobs_total||0)),item('Approved handoffs',String(r.length)),item('Authoritative writes','disabled','status-good')
    ].join(''):item('Unavailable',ingest.reason?.message||'Ingest API is not reachable','status-warn');

    $('adapter-list').innerHTML=a.length?a.map(x=>item(x.title||x.adapter_id,x.configured?`CONFIGURED · ${x.endpoint}`:`BLOCKED · set ${x.env_var}`,x.configured?'status-good':'status-warn')).join(''):item('No adapter data','Ingest may be offline or running in fixture mode','status-warn');
    const updateNote=u?.state_connected?` Updater: ${u.status}.`:' Updater telemetry is not connected yet.';
    $('message').textContent=(m && i?'Master and ingest are connected through the Control Center proxy.':m?'Master is online. Ingest is not currently reachable; the dedicated ingest page will fall back to fixture mode.':'Master runtime is unavailable.')+updateNote;
  }

  ensureUpdateSurface();
  $('refresh').onclick=()=>refresh().catch(e=>$('message').textContent=`Refresh failed: ${e.message}`);
  $('health').onclick=async()=>{try{$('message').textContent='Running Master health check…';const x=await post('/api/master/health',{});$('message').textContent=`Master health: ${x.overall||x.run?.status||'complete'}.`;await refresh()}catch(e){$('message').textContent=`Health check failed: ${e.message}`}};
  $('scan').onclick=async()=>{try{$('message').textContent='Scanning ingest drop…';const x=await post('/api/ingest/scan',{});$('message').textContent=`Ingest scan complete · ${(x.processed||[]).length} processed.`;await refresh()}catch(e){$('message').textContent=`Ingest scan unavailable: ${e.message}`}};
  refresh().catch(e=>$('message').textContent=`Initial load failed: ${e.message}`);
})();
