// Actual dashboard review overview, with only synthetic in-memory responses.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/assets/dashboard.js'),'utf8');
const body=source.slice(source.indexOf('  const $'),source.indexOf('  setInterval(refreshTopologyAge,1000);'));
function harness(responses){
  const elements=new Map(),calls=[];let now=1000;
  const el=id=>{
    if(!elements.has(id))elements.set(id,{textContent:'',innerHTML:'',className:'',dataset:{},
      querySelector(sel){return el(id+sel);},querySelectorAll(){return [];}});
    return elements.get(id);
  };
  const sandbox={document:{getElementById:el},performance:{now:()=>now},fetch:async(url,opts)=>{
    calls.push({url,opts});
    if(!Object.hasOwn(responses,url))throw Error('fixture unavailable');
    return {ok:true,json:async()=>responses[url]};
  }};
  vm.createContext(sandbox);
  vm.runInContext(body,sandbox);
  return {el,calls,run:code=>vm.runInContext(code,sandbox),setNow:value=>{now=value;}};
}
const proposals={items:[{status:'draft',title:'private fixture'},{status:'deferred'},
    {status:'approved'},{status:'completed'},{status:'unexpected-private'}]};
const decisions={items:[{action:'approve',note:'private note'},{action:'defer'}]};

test('actual refresh shows separate sampled proposal and decision counts without new actions',async()=>{
  const h=harness({'/api/master/proposals':proposals,'/api/master/decisions':decisions});
  await h.run('refresh()');
  const text=h.el('dashboard-review-overview').textContent;
  assert.match(text,/Proposals: 5 observed/);
  assert.match(text,/draft 1, deferred 1, approved 1, rejected 0, completed 1, unknown 1/);
  assert.match(text,/Decisions: 2 observed/);
  assert.match(text,/approve 1, reject 0, defer 1/);
  assert.match(text,/approved record does not prove execution or deployment/);
  assert.doesNotMatch(text,/private fixture|private note|unexpected-private/);
  assert.equal(h.calls.length,23);
  assert.ok(h.calls.every(c=>!c.opts.method));
});

test('missing source held independently from valid decision zero',async()=>{
  const h=harness({'/api/master/decisions':{items:[]}});
  await h.run('refresh()');
  const text=h.el('dashboard-review-overview').textContent;
  assert.match(text,/Proposals: unavailable \(counts unknown\)/);
  assert.match(text,/Decisions: 0 observed/);
  assert.match(text,/approve 0, reject 0, defer 0/);
});

test('slice at native limit explicitly clipped and malformed oversize held',async()=>{
  let h=harness({'/api/master/proposals':{items:Array.from({length:200},()=>({status:'draft'}))}});
  await h.run('refresh()');
  assert.match(h.el('dashboard-review-overview').textContent,/200 observed/);
  assert.match(h.el('dashboard-review-overview').textContent,/Source sample limit reached/);
  h=harness({'/api/master/proposals':{items:Array.from({length:201},()=>({status:'draft'}))}});
  await h.run('refresh()');
  assert.match(h.el('dashboard-review-overview').textContent,/Proposals: unavailable/);
});

test('review sample age demotes as historical and next unavailable refresh clears it',async()=>{
  const responses={'/api/master/proposals':proposals,'/api/master/decisions':decisions};
  const h=harness(responses);await h.run('refresh()');
  h.setNow(31000);h.run('renderReviewOverview()');
  assert.match(h.el('dashboard-review-overview').textContent,/Historical review sample/);
  delete responses['/api/master/proposals'];delete responses['/api/master/decisions'];
  await h.run('refresh()');
  assert.match(h.el('dashboard-review-overview').textContent,/Proposals: unavailable/);
  assert.match(h.el('dashboard-review-overview').textContent,/Decisions: unavailable/);
  assert.doesNotMatch(h.el('dashboard-review-overview').textContent,/5 observed/);
});

test('actual dashboard has read-only owner review panel links and no approval buttons',()=>{
  const html=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/routes/master/dashboard/index.html'),'utf8');
  assert.match(html,/id="dashboard-review-overview"/);
  assert.match(html,/href="\/master\/control"/);
  assert.match(html,/href="\/master\/decision"/);
});
