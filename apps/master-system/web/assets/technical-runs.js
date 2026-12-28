(() => {
  const $=id=>document.getElementById(id);
  if(!$('tr-open'))return;
  const root=$('tr-metrics'),status=$('tr-status');
  let generation=0;
  function clear(){
    generation++;root.replaceChildren();$('tr-token').value='';
    status.textContent='No authorized run. Counts unknown.';
  }
  function add(parent,tag,value){const el=document.createElement(tag);el.textContent=value;parent.append(el);return el;}
  // Inventory is a complete bounded snapshot, not a receipt or host-health proof.
  const stages=['artifact','entity','link','relational','semantic','learning','handoff'];
  const stepStates=['pending','running','retryable','completed','held','failed','cancelled'];
  const runStates=['planned','active','paused','cancelling','completed','held','failed','cancelled'];
  const record=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
  const count=x=>Number.isSafeInteger(x)&&x>=0&&x<=100;
  function equalCounts(actual, expected){
    return record(actual)&&Object.entries(actual).every(([key,value])=>stepStates.includes(key)&&count(value))&&
      stepStates.every(key=>(Object.hasOwn(actual,key)?actual[key]:0)===(expected.get(key)??0));
  }
  function reconcile(m){
    if(!record(m)||!count(m.total_steps)||!count(m.integrity_holds)||m.integrity_holds>m.total_steps||
       !Array.isArray(m.items)||m.items.length!==m.total_steps||!record(m.stage_counts))return false;
    const totals=new Map(),byStage=new Map(),identities=new Set();
    for(const row of m.items){
      if(!record(row)||!stages.includes(row.stage)||!stepStates.includes(row.state)||!count(row.attempts)||
         typeof row.item_id!=='string'||!row.item_id||row.item_id.length>96||
         !Number.isSafeInteger(row.ordinal)||row.ordinal<0)return false;
      const key=JSON.stringify([row.item_id,row.ordinal]);
      if(identities.has(key))return false;
      identities.add(key);
      totals.set(row.state,(totals.get(row.state)??0)+1);
      if(!byStage.has(row.stage))byStage.set(row.stage,new Map());
      const states=byStage.get(row.stage);
      states.set(row.state,(states.get(row.state)??0)+1);
    }
    return equalCounts(m.counts,totals)&&Object.keys(m.stage_counts).every(stage=>stages.includes(stage))&&
      stages.every(stage=>{
        const expected=byStage.get(stage)??new Map();
        return Object.hasOwn(m.stage_counts,stage)?equalCounts(m.stage_counts[stage],expected):expected.size===0;
      });
  }
  async function get(route,project,rid,token){
    const q=new URLSearchParams({project,run_id:rid});
    const response=await fetch('/api/identity/enrollment/runs/'+route+'?'+q,{
      cache:'no-store',credentials:'same-origin',headers:{Authorization:'Bearer '+token}});
    const data=await response.json();
    if(!response.ok||data.ok!==true||!data.result)throw new Error('unavailable');
    return data.result;
  }
  $('tr-open').onclick=async()=>{
    const project=$('tr-project').value.trim(),rid=$('tr-id').value.trim(),token=$('tr-token').value;
    clear();
    if(!project||!rid||token.length<32){status.textContent='Enter authorized project, run ID and token.';return;}
    const g=generation;
    status.textContent='Checking current run scope…';
    try{
      const [m,a]=await Promise.all([get('inventory',project,rid,token),get('alerts',project,rid,token)]);
      if(g!==generation)return;
      if(!reconcile(m)){
        status.textContent='Run inventory count mismatch or invalid metadata. Counts unknown.';
        return;
      }
      status.textContent='Run '+(runStates.includes(m.state)?m.state:'unknown')+' · '+m.total_steps+' steps · counts reconcile'+
        (m.integrity_holds?' · integrity hold present':'')+' · host acceptance not established';
      for(const [state,count] of Object.entries(m.counts))add(root,'div',state+': '+count);
      add(root,'div','Integrity holds: '+m.integrity_holds);
      for(const [stage,counts] of Object.entries(m.stage_counts))add(root,'div',stage+': '+Object.entries(counts).map(([k,v])=>k+' '+v).join(', '));
      add(root,'strong','Recorded alert categories (separate current read)');
      for(const [reason,count] of Object.entries(a.counts||{}))add(root,'div',reason+': '+count);
      const details=document.createElement('details');add(details,'summary','Checkpoint status');
      for(const row of m.items)add(details,'div',row.stage+' · '+row.state+' · '+row.reason+' · attempts '+row.attempts);
      root.append(details);
    }catch(_){
      if(g===generation){root.replaceChildren();status.textContent='Run scope denied or service unavailable. Counts unknown.';}
    }
  };
  $('tr-clear').onclick=clear;window.addEventListener('pagehide',clear);
})();
