(() => {
  const $=id=>document.getElementById(id);
  if(!$('enrollment-open'))return;
  const root=$('enrollment-records'),status=$('enrollment-status');
  let session=null, cursor=null, generation=0, busy=false;
  const seenPageIds=new Set();
  const key=()=>crypto.randomUUID();
  function message(text){status.textContent=text}
  function close(){
    generation++; session=null; cursor=null; busy=false;
    $('enrollment-token').value='';seenPageIds.clear();root.replaceChildren();
    $('enrollment-more').hidden=true;$('enrollment-refresh').disabled=true;
    message('No scoped session opened. Enrollment count is unknown.');
  }
  async function request(path,{body,query={},active=session}={}){
    if(!active)throw new Error('session_required');
    const q=new URLSearchParams({project:active.project,...query});
    const response=await fetch('/api/identity/enrollment/'+path+(body?'':'?'+q),{
      method:body?'POST':'GET',cache:'no-store',credentials:'same-origin',
      headers:{'Authorization':'Bearer '+active.token,...(body?{'Content-Type':'application/json'}:{})},
      ...(body?{body:JSON.stringify({project:active.project,...body})}:{})
    });
    let payload;try{payload=await response.json()}catch(_){throw new Error('enrollment_unavailable')}
    if(!response.ok||payload.ok!==true)throw new Error(response.status===403?'scope_denied':response.status===503?'enrollment_unavailable':'request_rejected');
    return payload.result;
  }
  function render(row){
    const card=document.createElement('article');card.className='assertion';
    const active=row.state==='candidate'||row.state==='confirmed';
    const knownState=['candidate','confirmed','declined','withdrawn','retired','deleted','merged'].includes(row.state);
    const validKind=row.kind==='person'||row.kind==='entity';
    const validRevision=Number.isSafeInteger(row.revision)&&row.revision>=1;
    const validId=typeof row.identity_id==='string'&&/^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$(?![\s\S])/u.test(row.identity_id);
    const validLabel=typeof row.display_label==='string'&&row.display_label.length<=320&&[...row.display_label].length<=160&&
      !!row.display_label.trim()&&!/\p{C}/u.test(row.display_label);
    const name=document.createElement('strong');
    name.textContent=active?(validLabel?row.display_label:validId?row.identity_id:'Label unavailable'):'Redacted record';
    card.append(name);
    const detail=document.createElement('small');
    detail.textContent=(validKind?row.kind:'unknown')+' · '+(knownState?row.state:'unknown')+
      ' · revision '+(validRevision?row.revision:'unavailable');card.append(detail);
    const actions=document.createElement('div');actions.className='actions';
    const reviewable=validKind&&validId&&validRevision;
    for(const action of (reviewable&&row.state==='candidate'?['confirm','decline','withdraw']:reviewable&&row.state==='confirmed'?['withdraw']:[])){
      const b=document.createElement('button');b.className='btn';b.textContent=action;b.onclick=()=>review(row,action);actions.append(b);
    }
    card.append(actions);root.append(card);
  }
  async function load(more=false){
    if(!session||busy)return;
    busy=true;const g=generation,active=session;
    if(!more){root.replaceChildren();cursor=null;seenPageIds.clear();}
    $('enrollment-more').hidden=true;
    try{
      const filter=$('enrollment-filter').value;
      const page=await request('page',{active,query:{limit:'50',...(cursor?{after:cursor}:{}),...(filter?{state:filter}:{})}});
      if(g!==generation)return;
      if(!Array.isArray(page?.items)||page.items.length>50)throw new Error('enrollment_unavailable');
      const ids=new Set();let previous=cursor;
      for(const row of page.items){
        if(!row||typeof row!=='object'||Array.isArray(row)||
           (filter&&row.state!==filter))throw new Error('enrollment_unavailable');
        if(typeof row.identity_id==='string'){
          if(ids.has(row.identity_id)||seenPageIds.has(row.identity_id)||
             (previous&&row.identity_id<=previous))throw new Error('enrollment_unavailable');
          ids.add(row.identity_id);previous=row.identity_id;
        }
      }
      if(page.next_after!==null &&
         (typeof page.next_after!=='string'||!/^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$(?![\s\S])/u.test(page.next_after)||
          page.next_after!==page.items.at(-1)?.identity_id||(cursor&&page.next_after<=cursor)))
        throw new Error('enrollment_unavailable');
      for(const id of ids)seenPageIds.add(id);
      page.items.forEach(render);cursor=page.next_after;
      $('enrollment-more').hidden=!cursor;
      message(root.children.length?root.children.length+' scoped record(s) displayed.':'No records in this authorized scope/filter.');
      $('enrollment-refresh').disabled=false;
    }catch(e){
      if(g!==generation)return;
      root.replaceChildren();cursor=null;seenPageIds.clear();
      message(e.message==='scope_denied'?'Access denied. Enrollment count is unknown.':'Enrollment unavailable or request rejected. Enrollment count is unknown.');
    }finally{if(g===generation)busy=false}
  }
  async function review(row,action){
    if(!session||busy)return;
    busy=true;const g=generation,active=session;
    try{
      if(action==='withdraw'){
        const preview=await request('privacy/preview',{active,body:{identity_id:row.identity_id,action:'withdraw'}});
        if(g!==generation)return;
        if(!window.confirm('Withdraw '+preview.members.length+' scoped record(s) for this explicitly authorized subject? Existing active scoped associations will be revoked.'))return;
        await request('privacy/commit',{active,body:{identity_id:row.identity_id,action:'withdraw',preview_token:preview.preview_token,operation_key:key(),confirm:true}});
      }else{
        if(!window.confirm(action+' this candidate at revision '+row.revision+'?'))return;
        await request('review',{active,body:{identity_id:row.identity_id,action,revision:row.revision,operation_key:key(),confirm:true}});
      }
      if(g===generation){busy=false;await load();}
    }catch(e){if(g===generation)message('Action not completed. Authorization or record state may have changed. Refresh before retrying.')}
    finally{if(g===generation)busy=false}
  }
  $('enrollment-open').onclick=()=>{
    const project=$('enrollment-project').value.trim(),token=$('enrollment-token').value;
    close();
    if(!project||token.length<32){message('Enter the authorized project and access token.');return}
    session={project,token};$('enrollment-refresh').disabled=false;load();
  };
  $('enrollment-close').onclick=close;
  $('enrollment-refresh').onclick=()=>load();
  $('enrollment-filter').onchange=()=>{if(session){generation++;busy=false;load();}};
  $('enrollment-more').onclick=()=>load(true);
  window.addEventListener('pagehide',close);
})();

(() => {
  const $=id=>document.getElementById(id);
  if(!$('technical-open'))return;
  const root=$('technical-edges'),status=$('technical-status');
  let session=null,cursor=null,generation=0,busy=false;
  // Presentation-only validation of returned declared edges. The service owns
  // scope and actual integrity; this view cannot independently verify either.
  const visible=new Map(),seenIds=new Map(),seenPairs=new Map();
  let held=0;
  const opaque=value=>typeof value==='string'&&/^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$(?![\s\S])/u.test(value);
  const edgeId=value=>typeof value==='string'&&/^tech-[a-f0-9]{64}$(?![\s\S])/u.test(value);
  const pairs={
    contains:['project:artifact','project:document','project:file','project:package','project:service'],
    references:['document:document','document:artifact','artifact:document'],
    derived_from:['artifact:artifact','artifact:file','file:file'],
    depends_on:['package:package','service:service','file:file'],
    attached_to:['artifact:artifact','file:artifact','document:artifact'],
    equivalent_version:['artifact:artifact','file:file','package:package','document:document']
  };
  const date=value=>{
    if(value===null)return true;
    if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}$(?![\s\S])/u.test(value)||value.startsWith('0000'))return false;
    const parsed=new Date(value+'T00:00:00Z');
    return Number.isFinite(parsed.getTime())&&parsed.toISOString().slice(0,10)===value;
  };
  function resetGraph(){visible.clear();seenIds.clear();seenPairs.clear();held=0;root.replaceChildren();}
  function validEdge(edge){
    if(!edge||typeof edge!=='object'||Array.isArray(edge)||!edgeId(edge.edge_id)||
       edge.ontology!=='MSC-TECHNICAL-ONTOLOGY-1.0'||!opaque(edge.from_id)||!opaque(edge.to_id)||
       edge.from_id===edge.to_id||typeof edge.predicate!=='string'||
       typeof edge.from_kind!=='string'||typeof edge.to_kind!=='string'||
       !Object.hasOwn(pairs,edge.predicate)||!pairs[edge.predicate].includes(edge.from_kind+':'+edge.to_kind)||
       (edge.predicate==='equivalent_version'&&edge.to_id<edge.from_id)||
       edge.grounding?.status!=='accepted_declared_edge'||edge.grounding?.scope_checked!==true||
       edge.grounding?.source_truth_verified!==false||edge.grounding?.inference_performed!==false||
       edge.grounding?.grants_authority!==false||!Array.isArray(edge.provenance)||
       edge.provenance.length<1||edge.provenance.length>1000)return false;
    const sources=new Set();
    for(const source of edge.provenance){
      if(!source||!opaque(source.source_id)||!opaque(source.occurrence_id)||!opaque(source.source_revision)||
         source.assertion_status!=='active'||source.polarity!=='positive'||
         !date(source.valid_from)||!date(source.valid_to)||!date(source.retain_until))return false;
      const key=JSON.stringify([source.source_id,source.occurrence_id,source.source_revision]);
      if(sources.has(key))return false;
      sources.add(key);
    }
    return true;
  }
  function holdPrevious(id){if(visible.delete(id))held++;}
  function consume(edge){
    if(!validEdge(edge)){held++;return;}
    const id=edge.edge_id,key=JSON.stringify([edge.predicate,edge.from_id,edge.to_id]);
    const duplicateId=seenIds.has(id),duplicatePair=seenPairs.has(key);
    if(duplicateId||duplicatePair){
      held++;holdPrevious(id);
      if(duplicatePair)holdPrevious(seenPairs.get(key));
    }else visible.set(id,render(edge));
    if(!duplicateId)seenIds.set(id,key);
    if(!duplicatePair)seenPairs.set(key,id);
  }
  function clear(){
    generation++;session=null;cursor=null;busy=false;
    $('technical-token').value='';resetGraph();
    $('technical-more').hidden=true;$('technical-refresh').disabled=true;
    status.textContent='No authorized graph session opened. Graph count is unknown.';
  }
  function add(parent,tag,value){
    const el=document.createElement(tag);el.textContent=value;parent.append(el);return el;
  }
  async function correction(source){
    if(!session||busy)return;
    const replacement=window.prompt('Enter the independently authorized replacement source revision.');
    if(!replacement)return;
    const g=generation,active=session;busy=true;
    const request=async (route,body)=>{
      const response=await fetch('/api/identity/enrollment/technical/correction/'+route,{
        method:'POST',cache:'no-store',credentials:'same-origin',
        headers:{Authorization:'Bearer '+active.token,'Content-Type':'application/json'},
        body:JSON.stringify({project:active.project,...body})});
      const payload=await response.json();
      if(!response.ok||payload.ok!==true)throw new Error('correction_denied');
      return payload.result;
    };
    try{
      const preview=await request('preview',{source_id:source.source_id,occurrence_id:source.occurrence_id,
        source_revision:source.source_revision,replacement_revision:replacement});
      if(g!==generation)return;
      const d=preview.replacement;
      if(!window.confirm('Confirm authorized revision '+d.source_revision+': '+d.from_id+' '+d.predicate+' '+d.to_id+
        '? The previous assertion remains in history.'))return;
      const result=await request('commit',{declaration:d,preview_token:preview.preview_token,confirm:true});
      if(g!==generation)return;
      busy=false;
      await load();
      if(g===generation&&result.status!=='active')status.textContent='Correction held or rejected. No automatic resolution performed.';
    }catch(_){
      if(g===generation)status.textContent='Correction unavailable or authorization changed. Refresh before retrying.';
    }finally{if(g===generation)busy=false;}
  }
  function render(edge){
    const card=document.createElement('article');card.className='assertion';
    add(card,'strong',edge.predicate+' · '+edge.from_kind+' → '+edge.to_kind);
    add(card,'small',edge.from_id+' → '+edge.to_id).className='mono';
    const details=document.createElement('details');
    add(details,'summary','Authorized source provenance ('+edge.provenance.length+')');
    for(const source of edge.provenance){
      add(details,'span','Source: '+source.source_id+' · occurrence: '+source.occurrence_id);
      add(details,'small','Revision: '+source.source_revision+' · effective from: '+(source.valid_from??'not declared')+
        ' · effective until (exclusive): '+(source.valid_to??'not declared')+' · retention until (exclusive): '+(source.retain_until??'not declared'));
      const button=add(details,'button','Preview authorized correction');
      button.type='button';button.className='btn';button.onclick=()=>correction(source);
    }
    card.append(details);return card;
  }
  async function load(more=false){
    if(!session||busy)return;
    const g=generation,active=session;busy=true;
    if(!more){cursor=null;resetGraph();}
    $('technical-more').hidden=true;
    status.textContent='Loading authorized technical evidence.';
    try{
      const q=new URLSearchParams({project:active.project,limit:'25',...(cursor?{after:cursor}:{})});
      const response=await fetch('/api/identity/enrollment/technical/page?'+q,{cache:'no-store',credentials:'same-origin',
        headers:{Authorization:'Bearer '+active.token}});
      const payload=await response.json();
      if(g!==generation)return;
      if(!response.ok||payload.ok!==true||!Array.isArray(payload.result?.items))throw new Error('scope_or_graph_unavailable');
      const page=payload.result;
      if(page.schema!=='MSC-TECHNICAL-RELATIONSHIP-1.0'||page.relationship_grounding!=='scoped_declared_edges_only'||
         page.inference_performed!==false||page.complete_graph_verified!==false||page.grants_authority!==false||
         page.items.length>25)throw new Error('scope_or_graph_unavailable');
      for(const edge of page.items)consume(edge);
      root.replaceChildren();
      for(const card of visible.values())root.append(card);
      const pagingInvalid=page.next!==null&&(!edgeId(page.next)||(cursor&&page.next<=cursor));
      cursor=pagingInvalid?null:page.next;
      $('technical-more').hidden=!cursor;$('technical-refresh').disabled=false;
      status.textContent=(visible.size||held?visible.size+' declared edge(s) displayed.':'No currently visible active edges for this credential.')+
        (held?' '+held+' record(s) held due to inconsistent returned evidence.':'')+
        (pagingInvalid?' Paging unavailable.':'');
    }catch(_){
      if(g!==generation)return;
      resetGraph();cursor=null;status.textContent='Graph access denied or unavailable. Graph count is unknown.';
    }finally{if(g===generation)busy=false}
  }
  $('technical-open').onclick=()=>{
    const project=$('technical-project').value.trim(),token=$('technical-token').value;
    clear();
    if(!project||token.length<32){status.textContent='Enter an authorized project and technical credential.';return}
    session={project,token};$('technical-refresh').disabled=false;load();
  };
  $('technical-clear').onclick=clear;
  $('technical-refresh').onclick=()=>load();
  $('technical-more').onclick=()=>load(true);
  window.addEventListener('pagehide',clear);
})();
