(() => {
  const $=id=>document.getElementById(id);
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let state={summary:{},jobs:[],providers:[]};
  async function req(url,opts={}){
    const r=await fetch(url,{cache:'no-store',...opts});let p={};try{p=await r.json()}catch(_){}
    if(!r.ok)throw new Error(p.detail||p.error||('HTTP '+r.status));return p;
  }
  function parseJson(raw,fallback){const text=String(raw||'').trim();if(!text)return fallback;return JSON.parse(text)}
  function renderProviders(){
    const kind=$('kind').value;
    const current=$('provider').value;
    const matches=(state.providers||[]).filter(p=>p.generator_kind===kind);
    $('provider').innerHTML='<option value="">Plan only — no provider</option>'+matches.map(p=>`<option value="${esc(p.provider_id)}">${esc(p.provider_id)}${p.adult_mode_allowed?' · adult-enabled':''}</option>`).join('');
    if(matches.some(p=>p.provider_id===current))$('provider').value=current;
  }
  async function refresh(){
    $('status').textContent='Refreshing generation registry…';
    try{
      const [x,pstate]=await Promise.all([req('/api/generation/state?limit=200'),req('/api/generation/providers')]);
      state={...x,providers:pstate.providers||[]};const s=x.summary||{};renderProviders();
      $('m-jobs').textContent=s.jobs??0;$('m-writing').textContent=s.writing??0;$('m-video').textContent=s.video??0;$('m-review').textContent=s.review_required??0;$('m-completed').textContent=s.completed??0;
      $('jobs').innerHTML=(x.jobs||[]).length?(x.jobs||[]).map(j=>{
        const executable=Boolean(j.provider)&&['draft','failed'].includes(j.status);
        const refs=(j.output_refs||[]).length?` · ${j.output_refs.length} output ref(s)`:'';
        return `<div class="job ${esc(j.status)}"><strong>${esc(j.generator_kind.toUpperCase())} · ${esc(j.status)}</strong><span>${esc(j.prompt)}</span><small>${j.adult_mode?'ADULT MODE · ':''}${esc((j.person_ids||[]).join(', ')||'no person context')} · provider ${esc(j.provider||'not configured')}${refs}</small><small>${esc((j.subjects||[]).map(s=>s.name+' ['+s.identity_type+']').join(' · ')||'no subjects')}</small><small class="mono">${esc(j.job_id)}</small><div class="actions"><button class="btn" data-open="${esc(j.job_id)}">Inspect context</button>${executable?'<button class="btn primary" data-execute="'+esc(j.job_id)+'">Execute</button>':''}</div></div>`;
      }).join(''):'<div class="notice">No generation plans yet.</div>';
      document.querySelectorAll('[data-open]').forEach(b=>b.onclick=()=>inspect(b.dataset.open));
      document.querySelectorAll('[data-execute]').forEach(b=>b.onclick=()=>executeJob(b.dataset.execute));
      const ps=pstate.summary||{};$('mode').textContent='LIVE · OWNER GATED';$('status').textContent=`Generation registry live · ${ps.providers||0} configured provider(s). Nothing executes automatically.`;
    }catch(e){$('mode').textContent='ERROR';$('status').textContent='Generation registry unavailable: '+e.message}
  }
  async function createJob(){
    try{
      const personIds=$('person-ids').value.split(',').map(x=>x.trim()).filter(Boolean);
      const subjects=parseJson($('subjects').value,[]);
      if(!Array.isArray(subjects))throw new Error('Subjects must be a JSON array');
      const style=parseJson($('style').value,{});
      if(!style||Array.isArray(style)||typeof style!=='object')throw new Error('Style controls must be a JSON object');
      const body={generator_kind:$('kind').value,prompt:$('prompt').value,person_ids:personIds,subjects,adult_mode:$('adult-mode').checked,style,provider:$('provider').value||null,created_by:'owner-admin'};
      const x=await req('/api/generation/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      $('status').textContent='Created generation plan '+x.job.job_id+'.';$('prompt').value='';await refresh();
    }catch(e){$('status').textContent='Generation plan rejected: '+e.message}
  }
  async function executeJob(id){
    if(!window.confirm('Execute this generation job through its configured provider now?'))return;
    $('status').textContent='Executing '+id+' through the configured provider…';
    try{
      const x=await req('/api/generation/jobs/'+encodeURIComponent(id)+'/execute',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({actor:'owner-admin'})});
      $('status').textContent='Generation completed · '+(x.job?.output_refs||[]).length+' output reference(s).';
      await refresh();
    }catch(e){$('status').textContent='Generation execution failed: '+e.message;await refresh()}
  }

  async function inspect(id){
    try{
      const x=await req('/api/generation/jobs/'+encodeURIComponent(id));const j=x.job||{};
      const ctx=j.context||{};const people=(ctx.human_identity||[]).map(p=>p.person_id).join(', ')||'none';const learned=(ctx.approved_learning||[]).length;
      window.alert('Job '+id+'\nKind: '+j.generator_kind+'\nStatus: '+j.status+'\nProvider: '+(j.provider||'none')+'\nIdentity context: '+people+'\nApproved learning observations: '+learned+'\nMedical included: '+String(ctx.medical_included===true)+'\nOutput refs: '+((j.output_refs||[]).join(', ')||'none'));
    }catch(e){$('status').textContent='Job inspection failed: '+e.message}
  }
  $('refresh').onclick=refresh;$('kind').onchange=renderProviders;$('create-job').onclick=createJob;refresh();
})();