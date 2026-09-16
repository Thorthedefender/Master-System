(() => {
  function ensureNav(){
    const nav=document.querySelector('.mainnav');
    if(!nav||nav.querySelector('a[href="/master/skills"]'))return;
    const homeostasis=nav.querySelector('a[href="/master/homeostasis"]');
    const a=document.createElement('a');a.href='/master/skills';a.textContent='Skills';
    homeostasis?.after(a);
  }
  function ensureNode(){
    const grid=document.querySelector('.topology');
    if(!grid||document.getElementById('node-skills'))return;
    const node=document.createElement('article');
    node.className='node';node.id='node-skills';node.dataset.state='offline';node.tabIndex=0;
    node.innerHTML='<div class="node-head"><div><span class="label">Capability</span><h3>Procedural Skills</h3></div><span class="node-state" data-role="state">OFFLINE</span></div><p data-role="detail">Waiting for procedural memory registry…</p><div class="node-links"><a class="inspect" href="/master/skills">Open skills →</a><a href="/master/brain">Brain</a></div>';
    node.style.cursor='pointer';
    node.onclick=e=>{if(!e.target.closest('a,button'))location.href='/master/skills';};
    node.onkeydown=e=>{if((e.key==='Enter'||e.key===' ')&&!e.target.closest('a,button')){e.preventDefault();location.href='/master/skills';}};
    grid.appendChild(node);
  }
  async function refresh(){
    const node=document.getElementById('node-skills');if(!node)return;
    try{
      const r=await fetch('/api/skills/state',{cache:'no-store'});if(!r.ok)throw new Error();
      const s=await r.json(),sum=s.summary||{};
      node.dataset.state='online';
      node.querySelector('[data-role="state"]').textContent='READY';
      node.querySelector('[data-role="detail"]').textContent=`${sum.active||0} active skill(s) · ${sum.outcomes||0} recorded outcome(s) · invocation disabled`;
    }catch(_){
      node.dataset.state='offline';node.querySelector('[data-role="state"]').textContent='OFFLINE';
      node.querySelector('[data-role="detail"]').textContent='Skill Selection unavailable';
    }
  }
  ensureNav();ensureNode();refresh();setInterval(refresh,10000);
})();
