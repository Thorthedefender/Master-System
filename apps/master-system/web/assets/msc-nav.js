(() => {
  const nav=document.querySelector('.mainnav');
  if(!nav)return;
  const current=(location.pathname.replace(/\/$/,'')||'/');
  const links=[
    ['/master/dashboard','Dashboard'],
    ['/master/brain','Brain'],
    ['/master/attention','Attention'],
    ['/master/decision','Decision'],
    ['/master/memory','Memory'],
    ['/master/world','World'],
    ['/master/fabrics','Fabrics'],
    ['/master/learning','Learning'],
    ['/master/ingest','Ingest'],
    ['/master/people','People'],
    ['/master/medical','Medical'],
    ['/master/generators','Generators'],
    ['/master/control','Control'],
    ['/master/handoff-lab','Handoff'],
    ['/master/connector','Connector'],
    ['/master/notifications','Notifications'],
    ['/master/remote','Remote'],
    ['/master/updates','Updates'],
    ['/master/migrations','Migrations'],
    ['/master/capabilities','Capabilities'],
    ['/master/audit','Audit']
  ];
  nav.innerHTML=links.map(([href,label])=>{
    const active=current===href || (current==='/msc' && href==='/master/dashboard');
    return '<a'+(active?' class="active"':'')+' href="'+href+'">'+label+'</a>';
  }).join('');
  nav.dataset.normalized='msc-canonical-v1';
})();