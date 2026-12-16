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
    const name=document.createElement('strong');name.textContent=row.display_label??row.identity_id;card.append(name);
    const detail=document.createElement('small');detail.textContent=row.kind+' · '+row.state+' · revision '+row.revision;card.append(detail);
    const actions=document.createElement('div');actions.className='actions';
    for(const action of (row.state==='candidate'?['confirm','decline','withdraw']:row.state==='confirmed'?['withdraw']:[])){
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
