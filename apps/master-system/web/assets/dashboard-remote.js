(() => {
  function ensureNav(){
    const n=document.querySelector('.mainnav');if(!n)return;
    const updates=n.querySelector('a[href="/master/updates"]');
    if(!n.querySelector('a[href="/master/remote"]')){const a=document.createElement('a');a.href='/master/remote';a.textContent='Remote';updates?.before(a);}
    if(!n.querySelector('a[href="/master/connector"]')){const a=document.createElement('a');a.href='/master/connector';a.textContent='Connector';updates?.before(a);}
    if(!n.querySelector('a[href="/master/notifications"]')){const a=document.createElement('a');a.href='/master/notifications';a.textContent='Notifications';updates?.before(a);}
  }
  function ensureRemoteNode(){const g=document.querySelector('.topology');if(!g||document.getElementById('node-remote'))return;const a=document.createElement('article');a.className='node';a.id='node-remote';a.dataset.state='offline';a.tabIndex=0;a.innerHTML='<div class="node-head"><div><span class="label">Reachability</span><h3>Remote Access</h3></div><span class="node-state" data-role="state">OFFLINE</span></div><p data-role="detail">Waiting for edge configuration…</p><div class="node-links"><a class="inspect" href="/master/remote">Open remote →</a></div>';a.style.cursor='pointer';a.onclick=e=>{if(!e.target.closest('a,button'))location.href='/master/remote';};g.appendChild(a);}
  function ensureConnectorNode(){
    const g=document.querySelector('.topology');if(!g)return;
    let n=document.getElementById('node-connector');
    if(!n){n=document.createElement('article');n.className='node';n.id='node-connector';g.appendChild(n);}
    n.tabIndex=0;n.style.cursor='pointer';
    n.innerHTML='<div class="node-head"><div><span class="label">Trusted Edge</span><h3>Secure Connector</h3></div><span class="node-state" data-role="state">CONNECTING</span></div><p data-role="detail">Device identity · sessions · notifications · audited routing</p><div class="node-links"><a class="inspect" href="/master/connector">Open connector →</a><a href="/master/notifications">Notifications</a><a href="/master/remote">Remote path</a></div>';
    n.onclick=e=>{if(!e.target.closest('a,button'))location.href='/master/connector';};
  }
  function loadTrustedNodes(){
    if(document.querySelector('script[data-msc-dashboard-connector]'))return;
    const s=document.createElement('script');s.src='/assets/dashboard-connector.js';s.dataset.mscDashboardConnector='1';document.body.appendChild(s);
  }
  async function refresh(){
    const n=document.getElementById('node-remote'),c=document.getElementById('node-connector');
    try{
      const r=await fetch('/api/remote/status',{cache:'no-store'});if(!r.ok)throw 0;const s=await r.json(),remote=s.remote||{};
      if(n){n.dataset.state=remote.configured?'online':'paused';n.querySelector('[data-role="state"]').textContent=remote.public_exposure?'HTTPS EDGE':(remote.configured?'PRIVATE':'LOCAL');n.querySelector('[data-role="detail"]').textContent=remote.public_exposure?`${remote.hostname||'public hostname'} · Connector is the only public MSC component`:(remote.configured?`${String(remote.mode||'edge').toUpperCase()} · device-bound path`:`${s.deployment_host||'portable'} · remote edge not configured`);}
      if(c){c.dataset.state=remote.device_bound_authentication?'online':'paused';c.querySelector('[data-role="state"]').textContent=remote.device_bound_authentication?'AUTH EDGE':'PARKED';}
    }catch(_){if(n){n.dataset.state='offline';n.querySelector('[data-role="state"]').textContent='OFFLINE';n.querySelector('[data-role="detail"]').textContent='Remote access status unavailable';}if(c){c.dataset.state='offline';c.querySelector('[data-role="state"]').textContent='OFFLINE';}}
    if(c){try{const r=await fetch('/api/connector-admin/state',{cache:'no-store'});if(r.ok){const s=await r.json(),m=s.summary||{};c.dataset.state='online';c.querySelector('[data-role="state"]').textContent='TRUSTED';c.querySelector('[data-role="detail"]').textContent=`${m.active_devices||0} active devices · ${m.active_sessions||0} sessions · ${m.pending_devices||0} pending · ${m.notifications||0} notifications`;}}catch(_){}}
  }
  ensureNav();ensureRemoteNode();ensureConnectorNode();loadTrustedNodes();refresh();setInterval(refresh,10000);
})();
