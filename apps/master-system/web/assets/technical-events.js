(() => {
  const $=id=>document.getElementById(id);
  if(!$('te-open'))return;
  const root=$('te-metrics'),status=$('te-status');
  let generation=0;
  function clear(){
    generation++;root.replaceChildren();$('te-token').value='';
    status.textContent='No authorized session. Counts unknown.';
  }
  function add(label,value){
    const row=document.createElement('div'),name=document.createElement('strong'),v=document.createElement('span');
    name.textContent=label+': ';v.textContent=value==null?'Unavailable':String(value);
    row.append(name,v);root.append(row);
  }
  const count=value=>Number.isSafeInteger(value)&&value>=0?value:null;
  const nonnegative=value=>typeof value==='number'&&Number.isFinite(value)&&value>=0?value:null;
  function utcStamp(value){
    // The journal emits fixed UTC ISO timestamps with six fractional digits.
    if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}\+00:00$/.test(value))return null;
    const millis=Date.parse(value);
    return Number.isFinite(millis)&&new Date(millis).toISOString()===value.slice(0,23)+'Z'?millis:null;
  }
  function validSnapshot(m){
    if(!m||m.schema!=='MSC-FABRIC-EVENT-1.0'||m.read_only!==true||
      m.external_effects_measured!==false||count(m.logical_events)===null)return false;
    const start=utcStamp(m.window_start),end=utcStamp(m.window_end);
    return start!==null&&end!==null&&end>start;
  }
  function renderMetrics(m){
    const logical=count(m.logical_events),physical=count(m.physical_occurrence_receipts),
      useful=count(m.useful_state_transitions),duplicates=count(m.duplicate_occurrences);
    const ratio=nonnegative(m.duplicate_per_logical_event);
    const ratioValid=logical>0&&physical!==null&&duplicates!==null&&duplicates<=physical&&ratio===duplicates/logical;
    const samples=count(m.lag_samples),total=count(m.lag_total);
    const coverage=samples!==null&&total!==null&&samples<=10000&&samples<=total&&
      (m.lag_truncated===false?samples===total:m.lag_truncated===true&&samples===10000&&total>samples);
    const oldest=coverage&&total>0?nonnegative(m.oldest_unresolved_seconds):null;
    const p50=nonnegative(m.lag_p50_seconds),p95=nonnegative(m.lag_p95_seconds);
    const quantiles=coverage&&total>0&&!m.lag_truncated&&oldest!==null&&p50!==null&&p95!==null&&p50<=p95&&p95<=oldest;
    add('Logical events',logical);add('Physical occurrence receipts',physical);
    add('Useful state transitions',useful!==null&&useful<=logical?useful:null);
    add('Duplicate occurrences per logical event',ratioValid?ratio:null);
    add('Consumer backlog',count(m.authorized_consumer_backlog));add('Held loops',count(m.held_loops));
    add('Alert conditions',count(m.alert_conditions));
    add('Lag samples',coverage?samples+' / '+total:null);
    add('p50 lag (seconds)',quantiles?p50:null);add('p95 lag (seconds)',quantiles?p95:null);
    add('Oldest unresolved (seconds)',oldest);
    if(!coverage)add('Quantile status','Sample coverage unavailable');
    else if(m.lag_truncated)add('Quantile status','Sample cap reached; percentiles withheld');
    else if(total===0)add('Quantile status','No lag samples');
    else if(!quantiles)add('Quantile status','Percentile values unavailable');
    add('External effects','Not measured');
  }
  $('te-open').onclick=async()=>{
    const project=$('te-project').value.trim(),token=$('te-token').value;
    clear();
    if(!project||token.length<32){status.textContent='Enter an authorized project and token.';return;}
    const g=generation;
    status.textContent='Loading scoped event efficiency…';
    try{
      const q=new URLSearchParams({project});
      const res=await fetch('/api/identity/enrollment/events/metrics?'+q,{cache:'no-store',credentials:'same-origin',
        headers:{Authorization:'Bearer '+token}});
      const data=await res.json();
      if(g!==generation)return;
      if(!res.ok||data.ok!==true||!validSnapshot(data.result))throw new Error('unavailable');
      const m=data.result;
      status.textContent='Authorized journal snapshot · UTC window '+m.window_start+' to '+m.window_end;
      renderMetrics(m);
    }catch(_){
      if(g===generation){root.replaceChildren();status.textContent='Scope denied or service unavailable. Counts unknown.';}
    }
  };
  $('te-clear').onclick=clear;
  window.addEventListener('pagehide',clear);
})();
