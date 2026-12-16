(() => {
  const $=id=>document.getElementById(id);
  if(!$('tm-open'))return;
  let session=null,cursor=null,generation=0,busy=false;
  const root=$('tm-records'),status=$('tm-status');
  function clear(){
    generation++;session=null;cursor=null;busy=false;root.replaceChildren();
    $('tm-token').value='';$('tm-more').hidden=true;$('tm-refresh').disabled=true;
    status.textContent='No authorized session. Memory count unknown.';
  }
  function add(parent,tag,text){
    const e=document.createElement(tag);e.textContent=text;parent.append(e);return e;
  }
  async function request(active,route,body,query={}){
    const q=new URLSearchParams({project:active.project,destination:active.destination,...query});
    const res=await fetch('/api/identity/enrollment/technical/memory/'+route+(body?'':'?'+q),{
      method:body?'POST':'GET',cache:'no-store',credentials:'same-origin',
      headers:{Authorization:'Bearer '+active.token,...(body?{'Content-Type':'application/json'}:{})},
      ...(body?{body:JSON.stringify({project:active.project,destination:active.destination,...body})}:{})});
    const data=await res.json();
    if(!res.ok||data.ok!==true)throw new Error('scope_or_service_unavailable');
    return data.result;
  }
  async function history(row,container,button){
    if(!session)return;
    const active=session,g=generation;button.disabled=true;
    try{
      const data=await request(active,'history',{source_id:row.source_id,occurrence_id:row.occurrence_id,source_revision:row.source_revision});
      if(g!==generation||!container.isConnected)return;
      container.replaceChildren();
      for(const event of data.events)add(container,'div','Revision '+event.revision+' · '+event.status+' · '+event.reason+' · '+event.recorded_at);
      add(container,'div','Current eligibility: '+data.eligibility_reason);
    }catch(_){
      if(g===generation&&container.isConnected)container.textContent='History unavailable or access changed.';
    }finally{if(g===generation)button.disabled=false;}
  }
  function render(row){
    const card=document.createElement('article');card.className='card';
    add(card,'strong',row.status+' · '+row.reason);
    add(card,'div','Source: '+row.source_id+' · '+row.occurrence_id+' · '+row.source_revision);
    add(card,'div',row.active_now?'Currently active accepted memory':'Not currently active');
    if(row.candidate_id){
      const button=add(card,'button','View revision history');button.className='btn';button.type='button';
      const detail=add(card,'div','');button.onclick=()=>history(row,detail,button);
    }
    root.append(card);
  }
  async function load(more=false){
    if(!session||busy)return;
    const g=generation,active=session;busy=true;
    if(!more){root.replaceChildren();cursor=null;}
    $('tm-more').hidden=true;status.textContent='Checking authorized memory records…';
    try{
      const metrics=await request(active,'reconciliation');
      const page=await request(active,'candidates',null,{limit:'25',...(cursor?{after:cursor}:{})});
      if(g!==generation)return;
      if(!Array.isArray(page.items)||typeof metrics.eligible_unique_assertions!=='number')throw new Error('invalid_response');
      page.items.forEach(render);cursor=page.next;
      $('tm-more').hidden=!cursor;$('tm-refresh').disabled=false;
      const eligible=metrics.eligible_unique_assertions,accepted=metrics.accepted_eligible_unique_assertions;
      status.textContent=eligible===0?'No currently eligible authorized assertions. Legacy memory count is unknown.':
        accepted+' of '+eligible+' eligible unique assertions accepted. '+root.children.length+' scoped records displayed.';
    }catch(_){
      if(g!==generation)return;
      root.replaceChildren();cursor=null;status.textContent='Memory unavailable or access denied. Counts unknown.';
    }finally{if(g===generation)busy=false;}
  }
  $('tm-open').onclick=()=>{
    const project=$('tm-project').value.trim(),destination=$('tm-destination').value.trim(),token=$('tm-token').value;
    clear();
    if(!project||!destination||token.length<32){status.textContent='Enter authorized project, destination and token.';return;}
    session={project,destination,token};$('tm-refresh').disabled=false;load();
  };
  $('tm-refresh').onclick=()=>load();
  $('tm-more').onclick=()=>load(true);
  $('tm-clear').onclick=clear;
  window.addEventListener('pagehide',clear);
})();
