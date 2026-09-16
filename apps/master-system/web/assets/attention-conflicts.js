(() => {
  const esc=value=>String(value??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  async function req(url,options={}){const r=await fetch(url,{cache:'no-store',...options});const p=await r.json().catch(()=>({}));if(!r.ok)throw new Error(p.detail||p.error||`${r.status}`);return p;}
  const post=(url,body)=>req(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  let state=null;

  function ensure(){
    if(document.getElementById('conflict-section'))return;
    const anchor=document.getElementById('curiosity-section')||document.getElementById('message')?.closest('section');
    const section=document.createElement('section');section.className='section card';section.id='conflict-section';
    section.innerHTML='<div class="label">Conflict Resolution Fabric</div><h2>Contradictory evidence stays visible</h2><p style="color:var(--muted)">When structured claims disagree, MSC preserves every source and candidate value. Selecting a resolution records owner/reviewer adjudication only; it does not rewrite Memory or World Model state.</p><div class="focus-items" id="conflict-items"></div>';
    anchor?.parentNode.insertBefore(section,anchor);
  }

  function render(){
    const root=document.getElementById('conflict-items');if(!root)return;
    const rows=state?.conflicts||[];
    root.innerHTML=rows.length?rows.map((x,ri)=>`<div class="focus-item ${x.status==='resolved'?'stale':''}"><span class="type">${esc(x.severity)} · ${esc(x.status)}</span><span class="weight">${(x.candidates||[]).length} claims</span><strong>${esc(x.claim_key)}</strong><span>${x.status==='open'?'Explicit arbitration required.':'Resolution recorded; authoritative state unchanged.'}</span><div style="display:grid;gap:6px;margin-top:9px">${(x.candidates||[]).map((c,ci)=>`<div style="border:1px solid var(--line);border-radius:9px;padding:8px"><small>${esc(c.source)} · confidence ${c.confidence==null?'—':Number(c.confidence).toFixed(2)}</small><strong style="font-size:.82rem;margin-top:3px">${esc(JSON.stringify(c.value))}</strong>${x.status==='open'?`<div class="actions" style="margin-top:7px"><button class="btn" data-conflict-row="${ri}" data-candidate-row="${ci}">Adjudicate this value</button></div>`:''}</div>`).join('')}</div>${x.resolution?`<small style="margin-top:8px">Resolved: ${esc(JSON.stringify(x.resolution.selected_value))} · ${esc(x.resolution.notes||'no notes')}</small>`:''}</div>`).join(''):'<div class="notice good">No structured evidence conflicts are currently recorded.</div>';
    document.querySelectorAll('[data-conflict-row]').forEach(btn=>btn.onclick=async()=>{
      const conflict=rows[Number(btn.dataset.conflictRow)],candidate=conflict?.candidates?.[Number(btn.dataset.candidateRow)];if(!conflict||!candidate)return;
      const notes=window.prompt('Optional resolution notes. This records adjudication only; it does not mutate authoritative state.','')??'';
      btn.disabled=true;try{await post('/api/conflicts/resolve',{conflict_id:conflict.conflict_id,selected_value:candidate.value,notes});await refresh();}finally{btn.disabled=false;}
    });
  }
  async function refresh(){try{state=await req('/api/conflicts/state');render();}catch(_){const root=document.getElementById('conflict-items');if(root)root.innerHTML='<div class="notice bad">Conflict Resolution Fabric unavailable.</div>';}}
  ensure();refresh();document.getElementById('refresh')?.addEventListener('click',()=>setTimeout(refresh,300));setInterval(refresh,10000);
})();
