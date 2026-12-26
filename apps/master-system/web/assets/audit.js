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
// Only explicitly zoned, calendar-valid timestamps are chronologically comparable.
function timestamp(value){
 if(typeof value!=='string')return null;
 const m=/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?(Z|[+-]\d{2}:\d{2})$/.exec(value);
 if(!m)return null;
 const [year,month,day,hour,minute,second]=m.slice(1,7).map(Number);
 const leap=year%4===0&&(year%100!==0||year%400===0);
 const days=[31,leap?29:28,31,30,31,30,31,31,30,31,30,31];
 if(!year||month<1||month>12||day<1||day>days[month-1]||hour>23||minute>59||second>59)return null;
 const instant=Date.parse(value.slice(0,19)+m[8]);
 if(!Number.isFinite(instant))return null;
 return {instant,fraction:Number((m[7]||'').padEnd(6,'0'))};
}
function recordTime(x){
 for(const [field,label] of [['created_at','Created'],['updated_at','Updated']]){
  const parsed=timestamp(x[field]);
  if(parsed)return {...parsed,label:label+': '+x[field]};
 }
 return null;
}
function newestFirst(a,b){
 if(!a._time)return b._time?1:a._index-b._index;
 if(!b._time)return -1;
 return b._time.instant-a._time.instant||b._time.fraction-a._time.fraction||a._index-b._index;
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
  ].map((x,_index)=>({...x,_index,_time:recordTime(x)}));
  const undated=rows.filter(x=>!x._time).length;
  $('events').innerHTML=rows.sort(newestFirst).slice(0,100).map(x=>`<div class="event"><strong>${esc(x._kind.toUpperCase())} · ${esc(x._title)}</strong><span>${esc(x._time?.label||'Time unavailable')}</span><small>${esc(x.note||x.summary||x.message||x.source||'')}</small></div>`).join('')||'<div class="notice">No recorded runtime activity yet.</div>';
  $('status').textContent='RECORDS';$('message').textContent='Counts describe returned records only, not total live state. Showing up to 100 records, dated records newest first.'+(undated?' '+undated+' without a comparable timestamp in returned activity.':'');
 }catch(e){if(generation===refreshGeneration)clearView('ERROR','Audit unavailable or incomplete. Counts and activity unknown.')}
}
$('refresh').onclick=load;load();