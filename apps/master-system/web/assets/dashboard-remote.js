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
  function ensureNotificationNode(){
    const g=document.querySelector('.topology');if(!g||document.getElementById('node-notifications'))return;
    const n=document.createElement('article');n.className='node';n.id='node-notifications';n.dataset.state='offline';n.tabIndex=0;n.style.cursor='pointer';
    n.innerHTML='<div class="node-head"><div><span class="label">Signal</span><h3>Notification Fabric</h3></div><span class="node-state" data-role="state">OFFLINE</span></div><p data-role="detail">Waiting for trusted device inbox…</p><div class="node-links"><a class="inspect" href="/master/notifications">Open notifications →</a><a href="/master/connector">Delivery edge</a></div>';
    n.onclick=e=>{if(!e.target.closest('a,button'))location.href='/master/notifications';};g.appendChild(n);
  }
  async function get(url){const r=await fetch(url,{cache:'no-store'});let p={};try{p=await r.json();}catch(_){}if(!r.ok)throw Object.assign(new Error(p.error||`HTTP ${r.status}`),{status:r.status});return p;}
  async function refresh(){
    const n=document.getElementById('node-remote'),c=document.getElementById('node-connector'),alerts=document.getElementById('node-notifications');
    try{
      const s=await get('/api/remote/status'),remote=s.remote||{};
      if(n){n.dataset.state=remote.configured?'online':'paused';n.querySelector('[data-role="state"]').textContent=remote.public_exposure?'HTTPS EDGE':(remote.configured?'PRIVATE':'LOCAL');n.querySelector('[data-role="detail"]').textContent=remote.public_exposure?`${remote.hostname||'public hostname'} · Connector is the only public MSC component`:(remote.configured?`${String(remote.mode||'edge').toUpperCase()} · device-bound path`:`${s.deployment_host||'portable'} · remote edge not configured`);}
    }catch(_){if(n){n.dataset.state='offline';n.querySelector('[data-role="state"]').textContent='OFFLINE';n.querySelector('[data-role="detail"]').textContent='Remote access status unavailable';}}

    const [meResult,inboxResult,adminResult]=await Promise.allSettled([
      get('/api/connector/me'),get('/api/connector/notifications?limit=200'),get('/api/connector-admin/state')
    ]);
    if(c){
      if(meResult.status==='fulfilled'){
        const session=meResult.value.session||{},role=session.role||'trusted device';
        c.dataset.state='online';c.querySelector('[data-role="state"]').textContent='TRUSTED';
        if(adminResult.status==='fulfilled'){
          const m=adminResult.value.summary||{};c.querySelector('[data-role="detail"]').textContent=`${m.active_devices||0} active devices · ${m.active_sessions||0} sessions · ${m.pending_devices||0} pending · ${role}`;
        }else c.querySelector('[data-role="detail"]').textContent=`Authenticated edge · ${role} · owner-admin controls restricted`;
      }else{
        c.dataset.state='degraded';c.querySelector('[data-role="state"]').textContent='DIRECT';c.querySelector('[data-role="detail"]').textContent='Dashboard opened outside a Secure Connector device session';
      }
    }
    if(alerts){
      if(inboxResult.status==='fulfilled'){
        const items=inboxResult.value.items||[],unread=items.filter(x=>!x.acknowledged_at),urgent=unread.filter(x=>['warning','critical'].includes(String(x.severity||'').toLowerCase()));
        alerts.dataset.state='online';alerts.querySelector('[data-role="state"]').textContent='ONLINE';alerts.querySelector('[data-role="detail"]').textContent=`${unread.length} unread · ${urgent.length} urgent · ${items.length} visible to this device`;
      }else{
        alerts.dataset.state='degraded';alerts.querySelector('[data-role="state"]').textContent='RESTRICTED';alerts.querySelector('[data-role="detail"]').textContent='Trusted inbox requires a Connector-authenticated device session';
      }
    }
  }
  ensureNav();ensureRemoteNode();ensureConnectorNode();ensureNotificationNode();refresh();setInterval(refresh,10000);
})();
