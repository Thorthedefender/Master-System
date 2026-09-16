(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const stamp = value => { if(!value)return '—'; const d=new Date(value); return Number.isNaN(d.getTime())?String(value):d.toLocaleString(); };
  let state=null, filter='all', hideStale=false, timer=null;

  async function req(url){ const r=await fetch(url,{cache:'no-store'}); const payload=await r.json().catch(()=>({})); if(!r.ok)throw new Error(payload.detail||payload.error||`${r.status} ${r.statusText}`); return payload; }
  function metric(id,value,tone=''){const el=$(id); if(!el)return; el.textContent=value; el.className=`value ${tone}`.trim();}
  function message(text,tone=''){const el=$('message');el.textContent=text;el.className=`notice ${tone}`.trim();}
  function pct(v){return `${Math.round(Number(v||0)*100)}%`;}

  function renderSummary(){
    const current=state?.current, summary=state?.summary||{};
    metric('m-context',current?'ACTIVE':'IDLE',current?'ok':'');
    metric('m-confidence',current?pct(current.confidence):'—',current&&current.confidence<.45?'warn':current?'ok':'');
    metric('m-load',current?pct(current.load_score):'—',current&&current.load_score>=.8?'warn':'');
    metric('m-items',summary.active_items??0);
    metric('m-meta',summary.open_meta??0,summary.open_meta?'warn':'ok');
    metric('m-unresolved',current?.unresolved?.length??0,current?.unresolved?.length?'warn':'ok');
    $('status').textContent=current?'FOCUSED':'IDLE'; $('status').className=`pill ${current?'good':''}`;
  }

  function renderFocus(){
    const current=state?.current;
    if(!current){
      $('focus-cycle').textContent='NO ACTIVE CYCLE'; $('focus-goal').textContent='Waiting for a cognitive cycle…';
      $('focus-status').textContent='Run Brain Center to establish active working context.';
      $('focus-confidence').textContent='—'; $('focus-load').textContent='—'; $('focus-updated').textContent='—';
      $('confidence-bar').style.width='0%'; $('load-bar').style.width='0%';
      $('unresolved').innerHTML='<div class="notice">No unresolved context because there is no active focus yet.</div>';
      return;
    }
    $('focus-cycle').textContent=`CYCLE ${String(current.cycle_id||'').slice(0,12)} · ${String(current.status||'active').toUpperCase()}`;
    $('focus-goal').textContent=current.goal||'Untitled goal';
    $('focus-status').textContent=`${Object.keys(current.observations||{}).length} observation(s) · ${(current.constraints||[]).length} constraint(s) · slot ${current.slot||'primary'}`;
    $('focus-confidence').textContent=pct(current.confidence); $('focus-load').textContent=pct(current.load_score); $('focus-updated').textContent=stamp(current.updated_at);
    $('confidence-bar').style.width=pct(current.confidence); $('load-bar').style.width=pct(current.load_score);
    const unresolved=current.unresolved||[];
    $('unresolved').innerHTML=unresolved.length?unresolved.map((x,i)=>`<div class="question"><strong>${i+1}. ${esc(x)}</strong><span>Needs evidence, outcome, or review before confidence should rise.</span></div>`).join(''):'<div class="notice good">No unresolved items are currently recorded.</div>';
  }

  function linkFor(item){ if(item.item_type==='memory')return '/master/memory'; if(item.item_type==='world_entity')return '/master/world'; if(item.item_type==='goal')return '/master/brain'; return null; }
  function renderItems(){
    const q=$('search').value.trim().toLowerCase();
    let items=state?.current?.items||[];
    items=items.filter(x=>(filter==='all'||x.item_type===filter)&&(!hideStale||x.status==='active'));
    if(q)items=items.filter(x=>`${x.item_type} ${x.label} ${x.detail}`.toLowerCase().includes(q));
    $('items').innerHTML=items.length?items.map(item=>{
      const href=linkFor(item); const body=`<div class="focus-item ${item.status==='stale'?'stale':''}"><span class="type">${esc(item.item_type)} · ${esc(item.status)}</span><span class="weight">weight ${Number(item.weight||0).toFixed(2)}</span><strong>${esc(item.label)}</strong><span>${esc(String(item.detail||'').slice(0,360))}</span><small>${esc(item.ref_id||'no ref')} · ${esc(stamp(item.updated_at))}</small></div>`;
      return href?`<a href="${href}" style="text-decoration:none;color:inherit">${body}</a>`:body;
    }).join(''):'<div class="notice">No working-context items match this filter.</div>';
  }

  function renderMeta(){
    const rows=state?.current?.metacognition||[];
    $('meta').innerHTML=rows.length?rows.map(x=>`<div class="meta ${esc(x.status)} ${esc(x.severity)}"><strong>${esc(x.code)} · ${esc(x.severity)}</strong><span>${esc(x.message)}</span><small>${esc(x.status)} · ${esc(stamp(x.updated_at))}</small></div>`).join(''):'<div class="notice">No metacognitive observations yet.</div>';
  }

  function renderEvents(){
    const rows=state?.events||[];
    $('events').innerHTML=rows.length?rows.slice(0,30).map(x=>`<div class="event"><div><strong>${esc(x.event_type)}</strong><span>${esc(x.payload?.goal||x.payload?.outcome||x.session_id||'context event')}</span></div><time>${esc(stamp(x.created_at))}</time></div>`).join(''):'<div class="notice">No attention events yet.</div>';
  }

  function render(){renderSummary();renderFocus();renderItems();renderMeta();renderEvents();}
  async function refresh({quiet=false}={}){try{if(!quiet)message('Refreshing active cognitive context…');state=await req('/api/attention/state');render();if(!quiet)message(state.current?'Attention Fabric online. Active context is inspectable and bounded.':'Attention Fabric online. No active context yet.','good');}catch(e){$('status').textContent='OFFLINE';$('status').className='pill bad';message(`Attention Fabric unavailable: ${e.message}`,'bad');}}

  document.querySelectorAll('[data-filter]').forEach(btn=>btn.onclick=()=>{filter=btn.dataset.filter;document.querySelectorAll('[data-filter]').forEach(x=>x.classList.toggle('active',x===btn));renderItems();});
  $('toggle-stale').onclick=()=>{hideStale=!hideStale;$('toggle-stale').textContent=hideStale?'Show stale':'Hide stale';renderItems();};
  $('search').oninput=renderItems; $('refresh').onclick=()=>refresh();
  $('auto').onclick=()=>{if(timer){clearInterval(timer);timer=null;$('auto').textContent='Auto refresh: off';}else{timer=setInterval(()=>refresh({quiet:true}),5000);$('auto').textContent='Auto refresh: 5s';}};
  refresh();
})();
