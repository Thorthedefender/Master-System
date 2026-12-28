(() => {
  const $=id=>document.getElementById(id);
  if(!$('tl-open'))return;
  const root=$('tl-records'),status=$('tl-status');
  let session=null,cursor=null,busy=false,generation=0;
  function clear(){
    generation++;session=null;cursor=null;busy=false;root.replaceChildren();
    $('tl-token').value='';$('tl-more').hidden=true;
    status.textContent='No authorized session. Count unknown.';
  }
  function add(parent,tag,value){const node=document.createElement(tag);node.textContent=value;parent.append(node);return node;}
  async function load(more=false){
    if(!session||busy)return;
    const active=session,g=generation;busy=true;
    if(!more){root.replaceChildren();cursor=null;}
    $('tl-more').hidden=true;status.textContent='Checking current learning scope…';
    try{
      const q=new URLSearchParams({project:active.project,limit:'25',...(cursor?{after:cursor}:{})});
      const response=await fetch('/api/identity/enrollment/learning/inventory?'+q,{cache:'no-store',credentials:'same-origin',
        headers:{Authorization:'Bearer '+active.token}});
      const data=await response.json();
      if(g!==generation)return;
      if(!response.ok||data.ok!==true||!Array.isArray(data.result?.items)||typeof data.result.active_review_count!=='number')throw new Error('unavailable');
      for(const item of data.result.items){
        const row=document.createElement('article');row.className='card';
        add(row,'strong',item.subject+' · '+item.lesson);
        add(row,'div',item.effective_state+' · '+item.policy.reason);
        add(row,'small',item.observations.length+' authorized observation(s); no automatic runtime effect');
        root.append(row);
      }
      cursor=data.result.next;$('tl-more').hidden=!cursor;
      status.textContent=data.result.active_review_count===0?'No active review items in this authorized scope. Native queue unknown.':
        data.result.active_review_count+' active scoped review items; '+(data.result.states.held||0)+' held.';
    }catch(_){
      if(g===generation){root.replaceChildren();cursor=null;status.textContent='Learning scope denied or service unavailable. Count unknown.';}
    }finally{if(g===generation)busy=false;}
  }
  $('tl-open').onclick=()=>{
    const project=$('tl-project').value.trim(),token=$('tl-token').value;
    clear();
    if(!project||token.length<32){status.textContent='Enter authorized project and token.';return;}
    session={project,token};load();
  };
  $('tl-clear').onclick=clear;$('tl-more').onclick=()=>load(true);
  window.addEventListener('pagehide',clear);
})();
