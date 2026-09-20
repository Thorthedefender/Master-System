(() => {
  const $=id=>document.getElementById(id);
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let state={summary:{},jobs:[]};
  async function req(url,opts={}){
    const r=await fetch(url,{cache:'no-store',...opts});let p={};try{p=await r.json()}catch(_){}
    if(!r.ok)throw new Error(p.detail||p.error||('HTTP '+r.status));return p;
  }
  function parseJson(raw,fallback){const text=String(raw||'').trim();if(!text)return fallback;return JSON.parse(text)}
  async function refresh(){
    $('status').textContent='Refreshing generation registry…';
    try{
      const x=await req('/api/generation/state?limit=200');state=x;const s=x.summary||{};
      $('m-jobs').textContent=s.jobs??0;$('m-writing').textContent=s.writing??0;$('m-video').textContent=s.video??0;$('m-review').textContent=s.review_required??0;$('m-completed').textContent=s.completed??0;
      $('jobs').innerHTML=(x.jobs||[]).length?(x.jobs||[]).map(j=>`<div class="job ${esc(j.status)}"><strong>${esc(j.generator_kind.toUpperCase())} · ${esc(j.status)}</strong><span>${esc(j.prompt)}</span><small>${j.adult_mode?'ADULT MODE · ':''}${esc((j.person_ids||[]).join(', ')||'no person context')} · provider ${esc(j.provider||'not configured')}</small><small>${esc((j.subjects||[]).map(s=>s.name+' ['+s.identity_type+']').join(' · ')||'no subjects')}</small><small class="mono">${esc(j.job_id)}</small><div class="actions"><button class="btn" data-open="${esc(j.job_id)}">Inspect context</button></div></div>`).join(''):'<div class="notice">No generation plans yet.</div>';
      document.querySelectorAll('[data-open]').forEach(b=>b.onclick=()=>inspect(b.dataset.open));
      $('mode').textContent='LIVE · PLANNING';$('status').textContent='Generation registry live. No provider is executed by this surface.';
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
  async function inspect(id){
    try{
      const x=await req('/api/generation/jobs/'+encodeURIComponent(id));const j=x.job||{};
      const ctx=j.context||{};const people=(ctx.human_identity||[]).map(p=>p.person_id).join(', ')||'none';const learned=(ctx.approved_learning||[]).length;
      window.alert('Job '+id+'\nKind: '+j.generator_kind+'\nStatus: '+j.status+'\nIdentity context: '+people+'\nApproved learning observations: '+learned+'\nMedical included: '+String(ctx.medical_included===true));
    }catch(e){$('status').textContent='Job inspection failed: '+e.message}
  }
  $('refresh').onclick=refresh;$('create-job').onclick=createJob;refresh();
})();