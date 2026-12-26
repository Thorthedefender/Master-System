const $=id=>document.getElementById(id);
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function get(p){const r=await fetch(p,{cache:'no-store'});const j=await r.json();if(!r.ok)throw Error(j.error||('HTTP '+r.status));return j}
let refreshGeneration=0;
function clearView(status,message){
 for(const id of ['m-decisions','m-proposals','m-tasks','m-issues'])$(id).textContent='—';
 $('events').innerHTML='<div class="notice">Recorded activity unavailable.</div>';
 $('status').textContent=status;$('message').textContent=message;
}
function records(value){
 if(!Array.isArray(value?.items)||value.items.some(x=>!x||typeof x!=='object'||Array.isArray(x)))throw Error('Incomplete audit records');
 return value.items;
}
async function load(){
 const generation=++refreshGeneration;
 clearView('LOADING','Refreshing recorded audit evidence…');
 try{
  const [d,p,t,i]=await Promise.all([get('/api/master/decisions'),get('/api/master/proposals'),get('/api/master/tasks'),get('/api/master/issues')]);
  if(generation!==refreshGeneration)return;
  const decisions=records(d), proposals=records(p), tasks=records(t), issueRecords=records(i);
  if(issueRecords.some(x=>typeof x.status!=='string'||!x.status.trim()))throw Error('Incomplete issue status');
  const issues=issueRecords.filter(x=>x.status==='open');
  $('m-decisions').textContent=decisions.length;$('m-proposals').textContent=proposals.length;$('m-tasks').textContent=tasks.length;$('m-issues').textContent=issues.length;
  const rows=[
   ...decisions.map(x=>({...x,_kind:'decision',_title:(x.action||'decision')+' · '+(x.target||'')})),
   ...proposals.map(x=>({...x,_kind:'proposal',_title:x.title||'proposal'})),
   ...tasks.map(x=>({...x,_kind:'task',_title:x.title||'task'})),
   ...issues.map(x=>({...x,_kind:'issue',_title:x.title||'issue'}))
  ].sort((a,b)=>String(b.created_at||b.updated_at||'').localeCompare(String(a.created_at||a.updated_at||''))).slice(0,100);
  $('events').innerHTML=rows.map(x=>`<div class="event"><strong>${esc(x._kind.toUpperCase())} · ${esc(x._title)}</strong><span>${esc(x.created_at||x.updated_at||'')}</span><small>${esc(x.note||x.summary||x.message||x.source||'')}</small></div>`).join('')||'<div class="notice">No recorded runtime activity yet.</div>';
  $('status').textContent='RECORDS';$('message').textContent='Counts describe returned records only, not total live state. Showing up to 100 recent records.';
 }catch(e){if(generation===refreshGeneration)clearView('ERROR','Audit unavailable or incomplete. Counts and activity unknown.')}
}
$('refresh').onclick=load;load();