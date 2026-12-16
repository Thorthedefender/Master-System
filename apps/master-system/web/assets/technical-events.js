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
      if(!res.ok||data.ok!==true||typeof data.result?.logical_events!=='number')throw new Error('unavailable');
      const m=data.result;
      status.textContent='Authorized journal only · UTC window '+m.window_start+' to '+m.window_end;
      add('Logical events',m.logical_events);add('Physical occurrence receipts',m.physical_occurrence_receipts);
      add('Useful state transitions',m.useful_state_transitions);add('Duplicate occurrences per logical event',m.duplicate_per_logical_event);
      add('Consumer backlog',m.authorized_consumer_backlog);add('Held loops',m.held_loops);add('Alert conditions',m.alert_conditions);
      add('p50 lag (seconds)',m.lag_p50_seconds);add('p95 lag (seconds)',m.lag_p95_seconds);
      add('Oldest unresolved (seconds)',m.oldest_unresolved_seconds);
      if(m.lag_truncated)add('Quantile status','Sample cap reached; percentiles withheld');
    }catch(_){
      if(g===generation){root.replaceChildren();status.textContent='Scope denied or service unavailable. Counts unknown.';}
    }
  };
  $('te-clear').onclick=clear;
  window.addEventListener('pagehide',clear);
})();
