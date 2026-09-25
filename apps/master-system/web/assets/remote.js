(() => {
  const $=id=>document.getElementById(id);
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  async function req(){const r=await fetch('/api/remote/status',{cache:'no-store'});let p={};try{p=await r.json();}catch(_){}if(!r.ok)throw new Error(p.error||`HTTP ${r.status}`);return p;}
  function metric(id,value,tone=''){const el=$(id);if(!el)return;el.textContent=value;el.className=`value ${tone}`.trim();}
  function render(s){
    const remote=s.remote||{},port=s.portability||{},safe=s.safety||{};
    metric('m-host',s.deployment_host||'portable');
    metric('m-mode',String(remote.mode||'disabled').toUpperCase(),remote.configured?'ok':'');
    metric('m-auth',remote.device_bound_authentication?'BOUND KEY':'NONE',remote.device_bound_authentication?'ok':'warn');
    metric('m-public',remote.public_exposure?'CONNECTOR':'CLOSED',remote.public_exposure?'warn':'ok');
    $('status').textContent=remote.configured?(remote.public_exposure?'SECURE EDGE':'PRIVATE EDGE'):'LOCAL ONLY';
    $('status').className=`pill ${remote.configured?'good':'warn'}`;
    $('addresses').innerHTML=`<div class="kv"><b>Stable app path</b><span class="mono">${esc(s.stable_entrypoint||'/msc')}</span></div><div class="kv"><b>LAN Connector</b><span class="mono">${esc(s.lan_url||'set MSC_LAN_URL on deployment')}</span></div><div class="kv"><b>Remote HTTPS</b><span class="mono">${esc(remote.url||'public hostname not enabled yet')}</span></div><div class="kv"><b>Hostname</b><span class="mono">${esc(remote.hostname||'not configured')}</span></div><div class="kv"><b>VPN required</b><span>${remote.vpn_required?'YES':'NO'}</span></div><div class="kv"><b>Remote enrollment</b><span>${remote.new_device_enrollment_remote?'ENABLED':'DISABLED · LAN enrollment only'}</span></div>`;
    $('portability').innerHTML=`<div class="kv"><b>Container runtime</b><span>${port.container_runtime?'YES':'NO'}</span></div><div class="kv"><b>Externalized persistent state</b><span>${port.persistent_state_externalized?'YES':'NO'}</span></div><div class="kv"><b>Client tied to host hardware</b><span>${port.host_identity_required_by_clients?'YES':'NO'}</span></div><div class="kv"><b>Master directly public</b><span>${safe.master_publicly_exposed?'YES':'NO'}</span></div><div class="kv"><b>Direct edge needs router/NAT mapping</b><span>${safe.router_port_forward_required?'YES':'NO'}</span></div>`;
    $('message').textContent=remote.public_exposure?'Direct HTTPS is enabled: TLS terminates at the public edge, then the Secure Connector requires an enrolled device signature and carries the device-bound person identity into MSC. New-device enrollment remains LAN-only by default.':'Direct HTTPS is not enabled on this host yet. LAN Connector operation remains available; no VPN overlay is required by the current design.';
    $('message').className=`notice ${remote.configured?'good':'warn'}`;
  }
  async function refresh(){try{render(await req());}catch(e){$('status').textContent='OFFLINE';$('status').className='pill bad';$('message').textContent=`Remote status unavailable: ${e.message}`;$('message').className='notice bad';}}
  $('refresh')?.addEventListener('click',refresh);refresh();setInterval(refresh,15000);
})();
