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
      if(typeof m.total_steps!=='number'||!Array.isArray(m.items)||!m.counts||!m.stage_counts)throw new Error('invalid');
      const sum=Object.values(m.counts).reduce((x,y)=>x+y,0);
      const stageSum=Object.values(m.stage_counts).reduce((x,c)=>x+Object.values(c).reduce((u,v)=>u+v,0),0);
      status.textContent='Run '+m.state+' · '+m.total_steps+' steps · '+(sum===m.total_steps&&stageSum===sum?'counts reconcile':'count mismatch')+
        ' · host acceptance not established';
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
