(() => {
  const $=id=>document.getElementById(id);
  if(!$('ts-open'))return;
  const root=$('ts-records'),status=$('ts-status');
  let session=null,cursor=null,busy=false,generation=0;
  function clear(){
    generation++;session=null;cursor=null;busy=false;root.replaceChildren();
    $('ts-token').value='';$('ts-more').hidden=true;
    status.textContent='No scoped session. Count unknown.';
  }
  function add(parent,tag,text){const node=document.createElement(tag);node.textContent=text;parent.append(node);return node;}
  async function load(more=false){
    if(!session||busy)return;
    const g=generation,active=session;busy=true;
    if(!more){root.replaceChildren();cursor=null;}
    $('ts-more').hidden=true;
    status.textContent='Checking current source authorization…';
    try{
      const q=new URLSearchParams({project:active.project,limit:'25',...(cursor?{after:cursor}:{})});
      const response=await fetch('/api/identity/enrollment/semantic/accepted?'+q,{
        cache:'no-store',credentials:'same-origin',headers:{Authorization:'Bearer '+active.token}});
      const payload=await response.json();
      if(g!==generation)return;
      if(!response.ok||payload.ok!==true||!Array.isArray(payload.result?.items))throw new Error('unavailable');
      for(const fact of payload.result.items){
        const card=document.createElement('article');card.className='card';
        add(card,'strong',fact.subject+' · '+fact.property+' · '+String(fact.value));
        const details=document.createElement('details');
        add(details,'summary','Authorized source provenance ('+fact.provenance.length+')');
        for(const p of fact.provenance){
          add(details,'div',p.source_id+' · revision '+p.source_revision);
          add(details,'small','Bytes '+p.start_byte+'–'+p.end_byte+' · '+p.transformation+' · '+p.extraction_quality);
          add(details,'div','Span SHA-256: '+p.span_sha256);
        }
        card.append(details);root.append(card);
      }
      cursor=payload.result.next;$('ts-more').hidden=!cursor;
      status.textContent=payload.result.visible_unique_records===0?'No currently accepted facts for this authorized scope.':
        payload.result.visible_unique_records+' current unique facts; '+root.children.length+' displayed.';
    }catch(_){
      if(g===generation){root.replaceChildren();cursor=null;status.textContent='Source authorization or service unavailable. Count unknown.';}
    }finally{if(g===generation)busy=false;}
  }
  $('ts-open').onclick=()=>{
    const project=$('ts-project').value.trim(),token=$('ts-token').value;
    clear();
    if(!project||token.length<32){status.textContent='Enter authorized project and token.';return;}
    session={project,token};load();
  };
  $('ts-more').onclick=()=>load(true);
  $('ts-clear').onclick=clear;
  window.addEventListener('pagehide',clear);
})();
