const $=id=>document.getElementById(id);
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function req(path,opts){const r=await fetch(path,{cache:'no-store',...(opts||{})});const j=await r.json();if(!r.ok)throw Error(j.error||('HTTP '+r.status));return j}
function classify(rows){
 const implemented=rows.filter(x=>String(x.implementation_status||'').startsWith('implemented')).length;
 const shell=rows.filter(x=>['shell','placeholder'].includes(String(x.implementation_status||''))).length;
 const unknown=rows.filter(x=>String(x.health_status||'unknown')==='unknown').length;
 $('m-total').textContent=rows.length;$('m-implemented').textContent=implemented;$('m-shell').textContent=shell;$('m-unknown').textContent=unknown;
}
async function load(){
 try{
  const x=await req('/api/master/capabilities');const rows=x.items||[];classify(rows);
  $('caps').innerHTML=rows.map(r=>`<div class="cap-row"><div><strong>${esc(r.title||r.route)}</strong><small>${esc(r.route)}</small></div><span>implementation<br><b class="${String(r.implementation_status||'').startsWith('implemented')?'tone-good':'tone-warn'}">${esc(r.implementation_status)}</b></span><span>contract<br><b>${esc(r.contract_status)}</b></span><span>health<br><b>${esc(r.health_status)}</b></span></div>`).join('')||'<div class="notice">No capabilities discovered.</div>';
  $('status').textContent='LIVE';$('message').textContent='Registry loaded from current runtime evidence.';
 }catch(e){$('status').textContent='ERROR';$('message').textContent=e.message}
}
$('refresh').onclick=load;
$('rescan').onclick=async()=>{try{await req('/api/master/capabilities',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});await load()}catch(e){$('message').textContent=e.message}};
load();