(() => {
  const nav=document.querySelector('.mainnav');
  if(!nav)return;

  const current=(location.pathname.replace(/\/$/,'')||'/');
  const HISTORY_KEY='msc-safe-nav-history-v1';
  const links=[
    ['/master/dashboard','Dashboard'],
    ['/master/brain','Brain'],
    ['/master/memory','Memory'],
    ['/master/world','World'],
    ['/master/learning','Learning'],
    ['/master/ingest','Ingest'],
    ['/master/people','People'],
    ['/master/medical','Medical'],
    ['/master/financial','Financial'],
    ['/master/calendar','Calendar'],
    ['/master/generators','Generators']
  ];
  const systemLinks=[
    ['/master/notifications','Notifications'],
    ['/master/updates','Updates'],
    ['/master/remote','Remote'],
    ['/master/connector','Connector'],
    ['/master/migrations','Migrations'],
    ['/master/audit','Audit']
  ];

  function routeKey(){
    const path=(location.pathname.replace(/\/$/,'')||'/');
    if(path==='/msc') return '/master/dashboard';
    if(!path.startsWith('/master/')) return null;
    return path + location.search;
  }

  function historyList(){
    try{
      const value=JSON.parse(sessionStorage.getItem(HISTORY_KEY)||'[]');
      return Array.isArray(value)?value.filter(x=>typeof x==='string'&&x.startsWith('/master/')):[];
    }catch(_err){return [];}
  }

  // Browser storage may be disabled or full. Navigation must remain usable.
  function saveHistory(items){
    try{
      sessionStorage.setItem(HISTORY_KEY,JSON.stringify(items));
      return true;
    }catch(_err){return false;}
  }

  function remember(){
    const route=routeKey();
    if(!route)return;
    const items=historyList();
    if(items[items.length-1]!==route)items.push(route);
    saveHistory(items.slice(-40));
  }

  function goBack(){
    const route=routeKey();
    const items=historyList();
    while(items.length && items[items.length-1]===route)items.pop();
    const target=items.pop()||'/master/dashboard';
    // If we cannot remove the previous entry, do not follow stale history.
    location.assign(saveHistory(items)?target:'/master/dashboard');
  }

  remember();
  const renderLink=([href,label])=>{
    const active=current===href || (current==='/msc' && href==='/master/dashboard');
    return '<a'+(active?' class="active"':'')+' href="'+href+'">'+label+'</a>';
  };
  const systemActive=systemLinks.some(([href])=>current===href);
  nav.innerHTML=
    '<a href="#" data-msc-back="1" title="Return to the previous MSC page">← Back</a>'+
    links.map(renderLink).join('')+
    '<details class="msc-nav-system"'+(systemActive?' open':'')+'>'+
      '<summary'+(systemActive?' class="active"':'')+'>System</summary>'+
      '<div class="msc-nav-system-menu">'+systemLinks.map(renderLink).join('')+'</div>'+
    '</details>';

  const back=nav.querySelector('[data-msc-back="1"]');
  if(back)back.addEventListener('click',event=>{event.preventDefault();goBack();});

  document.addEventListener('keydown',event=>{
    if(event.altKey && event.key==='ArrowLeft'){
      event.preventDefault();
      goBack();
    }
  });

  nav.dataset.normalized='msc-primary-v2';
})();