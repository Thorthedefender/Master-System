(() => {
  const $=id=>document.getElementById(id);
  if(!$('enrollment-open'))return;
  const root=$('enrollment-records'),status=$('enrollment-status');
  let session=null, cursor=null, generation=0, busy=false;
  const key=()=>crypto.randomUUID();
  function message(text){status.textContent=text}
  function close(){
    generation++; session=null; cursor=null; busy=false;
    $('enrollment-token').value='';root.replaceChildren();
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
    if(!more){root.replaceChildren();cursor=null;}
    $('enrollment-more').hidden=true;
    try{
      const filter=$('enrollment-filter').value;
      const page=await request('page',{active,query:{limit:'50',...(cursor?{after:cursor}:{}),...(filter?{state:filter}:{})}});
      if(g!==generation)return;
      if(!Array.isArray(page.items))throw new Error('enrollment_unavailable');
      page.items.forEach(render);cursor=page.next_after;
      $('enrollment-more').hidden=!cursor;
      message(root.children.length?root.children.length+' scoped record(s) displayed.':'No records in this authorized scope/filter.');
      $('enrollment-refresh').disabled=false;
    }catch(e){
      if(g!==generation)return;
      root.replaceChildren();cursor=null;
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
  function clear(){
    generation++;session=null;cursor=null;busy=false;
    $('technical-token').value='';root.replaceChildren();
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
    card.append(details);root.append(card);
  }
  async function load(more=false){
    if(!session||busy)return;
    const g=generation,active=session;busy=true;
    if(!more){cursor=null;root.replaceChildren();}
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
      for(const edge of page.items)render(edge);
      cursor=page.next;
      $('technical-more').hidden=!cursor;$('technical-refresh').disabled=false;
      status.textContent=root.children.length?root.children.length+' authorized active edge(s) displayed.':'No currently visible active edges for this credential.';
    }catch(_){
      if(g!==generation)return;
      root.replaceChildren();cursor=null;status.textContent='Graph access denied or unavailable. Graph count is unknown.';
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
