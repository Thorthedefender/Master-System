(() => {
  const esc=value=>String(value??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const pct=v=>`${Math.round(Number(v||0)*100)}%`;
  async function load(){const [ar,cr]=await Promise.all([fetch('/api/attention/state',{cache:'no-store'}),fetch('/api/curiosity/state',{cache:'no-store'})]);if(!ar.ok)throw new Error(`attention ${ar.status}`);return {attention:await ar.json(),curiosity:cr.ok?await cr.json():{items:[],summary:{open:0}}};}

  function ensureNav(){const nav=document.querySelector('.mainnav');if(!nav||nav.querySelector('a[href="/master/attention"]'))return;const world=nav.querySelector('a[href="/master/world"]');const a=document.createElement('a');a.href='/master/attention';a.textContent='Attention';world?.after(a);}
  function ensurePanel(){
    if(document.getElementById('brain-attention-panel'))return;
    const pipeline=document.getElementById('pipeline')?.closest('section'); if(!pipeline)return;
    pipeline.insertAdjacentHTML('afterend',`<section class="section card" id="brain-attention-panel"><div class="label">Attention + Metacognition + Curiosity</div><h2>Active working context</h2><div id="brain-attention-body" class="output"><div class="notice">Waiting for active context…</div></div><div class="actions section"><a class="btn" href="/master/attention">Open Attention Center</a></div></section>`);
  }
  function render(bundle){
    const root=document.getElementById('brain-attention-body');if(!root)return;const c=bundle?.attention?.current;const questions=(bundle?.curiosity?.items||[]).filter(x=>x.status==='open').slice(0,4);
    if(!c){root.innerHTML='<div class="notice">No active context yet. The next cognitive cycle will create one.</div>';return;}
    const open=(c.metacognition||[]).filter(x=>x.status==='open');
    const top=(c.items||[]).filter(x=>x.status==='active').slice(0,5);
    root.innerHTML=`<div class="output-card goodbox"><strong>${esc(c.goal)}</strong><span>confidence ${pct(c.confidence)} · cognitive load ${pct(c.load_score)} · ${esc(c.status)} · ${open.length} open meta · ${questions.length} top curiosity question(s)</span></div>${(c.unresolved||[]).slice(0,3).map(x=>`<div class="output-card risk"><strong>Unresolved</strong><span>${esc(x)}</span></div>`).join('')}${questions.map(x=>`<div class="output-card"><strong>Curiosity · ${esc(x.evidence_kind)}</strong><span>priority ${Number(x.priority||0).toFixed(2)} · ${esc(x.question)}</span></div>`).join('')}${top.map(x=>`<div class="output-card"><strong>${esc(x.item_type)} · ${esc(x.label)}</strong><span>weight ${Number(x.weight||0).toFixed(2)} · ${esc(String(x.detail||'').slice(0,180))}</span></div>`).join('')}`;
  }
  async function refresh(){try{render(await load());}catch(_){const root=document.getElementById('brain-attention-body');if(root)root.innerHTML='<div class="notice bad">Attention context unavailable.</div>';}}
  ensureNav();ensurePanel();refresh();
  document.getElementById('run-cycle')?.addEventListener('click',()=>setTimeout(refresh,900));
  document.getElementById('submit-feedback')?.addEventListener('click',()=>setTimeout(refresh,900));
  document.getElementById('refresh')?.addEventListener('click',()=>setTimeout(refresh,350));
  setInterval(refresh,10000);
})();
