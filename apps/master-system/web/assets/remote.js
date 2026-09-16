(() => {
  const $=id=>document.getElementById(id);
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  async function req(){const r=await fetch('/api/remote/status',{cache:'no-store'});let p={};try{p=await r.json();}catch(_){}if(!r.ok)throw new Error(p.error||`HTTP ${r.status}`);return p;}
  function metric(id,value,tone=''){const el=$(id);if(!el)return;el.textContent=value;el.className=`value ${tone}`.trim();}
  function render(s){
    const remote=s.remote||{},port=s.portability||{};
    metric('m-host',s.deployment_host||'portable');
    metric('m-mode',String(remote.mode||'disabled').toUpperCase(),remote.mode!=='disabled'?'ok':'');
    metric('m-configured',remote.configured?'YES':'NO',remote.configured?'ok':'warn');
    metric('m-public',remote.public_exposure?'YES':'NO',remote.public_exposure?'bad':'ok');
    $('status').textContent=remote.configured?'PRIVATE REMOTE READY':'LOCAL ONLY';$('status').className=`pill ${remote.configured?'good':'warn'}`;
    $('addresses').innerHTML=`<div class="kv"><b>Stable app path</b><span class="mono">${esc(s.stable_entrypoint||'/msc')}</span></div><div class="kv"><b>LAN</b><span class="mono">${esc(s.lan_url||'set MSC_LAN_URL on deployment')}</span></div><div class="kv"><b>Remote</b><span class="mono">${esc(remote.url||'tailnet URL not configured yet')}</span></div><div class="kv"><b>Tailnet hostname</b><span class="mono">${esc(remote.hostname||'not configured')}</span></div>`;
    $('portability').innerHTML=`<div class="kv"><b>Container runtime</b><span>${port.container_runtime?'YES':'NO'}</span></div><div class="kv"><b>Externalized persistent state</b><span>${port.persistent_state_externalized?'YES':'NO'}</span></div><div class="kv"><b>Client tied to host identity</b><span>${port.host_identity_required_by_clients?'YES':'NO'}</span></div><div class="kv"><b>Router port-forward required</b><span>${s.safety?.router_port_forward_required?'YES':'NO'}</span></div>`;
    $('message').textContent=remote.configured?'Remote access is configured as a private overlay. Install/sign in to the matching VPN client on the phone, then use the remote /msc URL.':'Remote access is not configured on this host yet. LAN operation remains available.';
    $('message').className=`notice ${remote.configured?'good':'warn'}`;
  }
  async function refresh(){try{render(await req());}catch(e){$('status').textContent='OFFLINE';$('status').className='pill bad';$('message').textContent=`Remote status unavailable: ${e.message}`;$('message').className='notice bad';}}
  $('refresh')?.addEventListener('click',refresh);refresh();setInterval(refresh,15000);
})();
