(() => {
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  function ensureNav(){
    const nav=document.querySelector('.mainnav');if(!nav||nav.querySelector('a[href="/master/skills"]'))return;
    const homeostasis=nav.querySelector('a[href="/master/homeostasis"]');
    const a=document.createElement('a');a.href='/master/skills';a.textContent='Skills';homeostasis?.after(a);
  }
  function ensurePanel(){
    if(document.getElementById('brain-skills-panel'))return;
    const anchor=document.getElementById('brain-homeostasis-panel')||document.getElementById('brain-decision-panel')||document.getElementById('brain-attention-panel');
    if(!anchor)return;
    anchor.insertAdjacentHTML('afterend','<section class="section card" id="brain-skills-panel"><div class="label">Procedural Memory + Skill Selection</div><h2>What MSC knows how to do</h2><div id="brain-skills-body" class="output"><div class="notice">No skill match state yet.</div></div><div class="actions section"><a class="btn" href="/master/skills">Open Skill Center</a></div></section>');
  }
  function renderSelection(selection){
    const root=document.getElementById('brain-skills-body');if(!root)return;
    const matches=(selection?.matches||[]).slice(0,6);
    if(!matches.length){root.innerHTML='<div class="notice">No matching procedural skill was found for the current plan.</div>';return;}
    root.innerHTML=matches.map((x,i)=>`<div class="output-card ${x.preconditions_satisfied?'goodbox':'risk'}"><strong>${i+1}. ${esc(x.name)}</strong><span>match ${Math.round(Number(x.match_score||0)*100)}% · preconditions ${x.preconditions_satisfied?'satisfied':'blocked'} · success history ${Math.round(Number(x.success_score||0)*100)}% · invocation DISABLED</span>${(x.blockers||[]).slice(0,3).map(b=>`<span>${esc(b)}</span>`).join('')}</div>`).join('');
  }
  async function refresh(){
    const root=document.getElementById('brain-skills-body');if(!root)return;
    try{
      const r=await fetch('/api/brain/state',{cache:'no-store'});if(!r.ok)throw new Error();
      const s=await r.json();
      const recent=(s.recent||[])[0];
      if(recent?.skill_selection){renderSelection(recent.skill_selection);return;}
      const skills=s.skills?.skills||[];
      if(!skills.length){root.innerHTML='<div class="notice">No procedural skills registered yet.</div>';return;}
      root.innerHTML=`<div class="output-card"><strong>${skills.length} stored skill(s)</strong><span>Run a cognitive cycle to match procedures against the candidate plan. Matching never invokes a capability.</span></div>`;
    }catch(_){root.innerHTML='<div class="notice bad">Skill Selection unavailable.</div>';}
  }
  ensureNav();ensurePanel();refresh();
  document.getElementById('run-cycle')?.addEventListener('click',()=>setTimeout(refresh,1200));
  document.getElementById('refresh')?.addEventListener('click',()=>setTimeout(refresh,350));
  setInterval(refresh,10000);
})();
