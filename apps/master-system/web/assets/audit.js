const $=id=>document.getElementById(id);
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function get(p){const r=await fetch(p,{cache:'no-store'});const j=await r.json();if(!r.ok)throw Error(j.error||('HTTP '+r.status));return j}
async function load(){
 try{
  const [d,p,t,i]=await Promise.all([get('/api/master/decisions'),get('/api/master/proposals'),get('/api/master/tasks'),get('/api/master/issues')]);
  const decisions=d.items||[], proposals=p.items||[], tasks=t.items||[], issues=(i.items||[]).filter(x=>x.status==='open');
  $('m-decisions').textContent=decisions.length;$('m-proposals').textContent=proposals.length;$('m-tasks').textContent=tasks.length;$('m-issues').textContent=issues.length;
  const rows=[
   ...decisions.map(x=>({...x,_kind:'decision',_title:(x.action||'decision')+' · '+(x.target||'')})),
   ...proposals.map(x=>({...x,_kind:'proposal',_title:x.title||'proposal'})),
   ...tasks.map(x=>({...x,_kind:'task',_title:x.title||'task'})),
   ...issues.map(x=>({...x,_kind:'issue',_title:x.title||'issue'}))
  ].sort((a,b)=>String(b.created_at||b.updated_at||'').localeCompare(String(a.created_at||a.updated_at||''))).slice(0,100);
  $('events').innerHTML=rows.map(x=>`<div class="event"><strong>${esc(x._kind.toUpperCase())} · ${esc(x._title)}</strong><span>${esc(x.created_at||x.updated_at||'')}</span><small>${esc(x.note||x.summary||x.message||x.source||'')}</small></div>`).join('')||'<div class="notice">No recorded runtime activity yet.</div>';
  $('status').textContent='LIVE';$('message').textContent='Audit assembled from durable Master runtime records.';
 }catch(e){$('status').textContent='ERROR';$('message').textContent=e.message}
}
$('refresh').onclick=load;load();