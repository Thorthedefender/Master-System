// Actual fixed dashboard read polling functions in a synthetic DOM.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/assets/dashboard.js'),'utf8');
const body=source.slice(source.indexOf('  const $'),source.indexOf('  setInterval(refreshTopologyAge,1000);'));
const report=(revision='fixture:1',age=1)=>({schema:'MSC-MASTER-TOPOLOGY-1.0',nodes:[{
 id:'fixture',kind:'native_service',configured:true,health_current:true,evidence:'native_health_http',health:'healthy',
 freshness:'current',source_revision:revision,last_observation_at:'2026-01-01T00:00:00Z',
 evidence_age_seconds:age,freshness_ttl_seconds:30,reachability:'reachable'}],edges:[],concerns:[]});
function harness(){
  const elements=new Map(),requests=[],age={dataset:{topologyAge:'0'},textContent:'1s'};
  function el(id){
    if(!elements.has(id))elements.set(id,{textContent:'',html:'',writes:0,dataset:{},
      querySelector(sel){return el(id+sel);},querySelectorAll(sel){return id==='topology-evidence'&&sel==='[data-topology-age]'?[age]:[];},
      get innerHTML(){return this.html;},set innerHTML(v){this.html=v;this.writes++;}});
    return elements.get(id);
  }
  const document={getElementById:el,hidden:false};
  let now=1000;
  const sandbox={document,performance:{now:()=>now},fetch:(url,opts)=>new Promise((resolve,reject)=>requests.push({url,opts,resolve,reject}))};
  vm.createContext(sandbox);vm.runInContext(body,sandbox);
  return {el,document,requests,age,setNow:t=>{now=t;},run:code=>vm.runInContext(code,sandbox)};
}
const answer=(request,value)=>request.resolve({ok:true,json:async()=>value});
const flush=()=>new Promise(resolve=>setImmediate(resolve));

test('auto polling paused while hidden and while any existing read is outstanding',async()=>{
  const h=harness();
  h.document.hidden=true;await h.run('autoRefreshTick()');assert.equal(h.requests.length,0);
  h.document.hidden=false;const first=h.run('autoRefreshTick()');assert.equal(h.requests.length,23);
  await h.run('autoRefreshTick()');assert.equal(h.requests.length,23);
  for(const req of h.requests.slice(1))answer(req,{ok:true});
  await first;
  // Topology read is still outstanding even when other requests settled.
  await h.run('autoRefreshTick()');assert.equal(h.requests.length,23);
  answer(h.requests[0],report());await flush();
  const second=h.run('autoRefreshTick()');assert.equal(h.requests.length,46);
  for(const req of h.requests.slice(23))answer(req,req.url==='/api/master/topology'?report():{ok:true});
  await second;await flush();
  assert.ok(h.requests.every(r=>!r.opts.method));
});

test('unchanged quiet topology receipt updates age without DOM recomputation',async()=>{
  const h=harness();
  const first=h.run('refreshEpoch=1;loadTopology(1,false)');answer(h.requests[0],report());await first;
  const panel=h.el('topology-evidence'),writes=panel.writes;
  h.setNow(2000);
  const next=h.run('refreshEpoch=2;loadTopology(2,true)');answer(h.requests[1],report('fixture:1',2));await next;
  assert.equal(panel.writes,writes);
  assert.equal(h.age.textContent,'2s');
  const changed=h.run('refreshEpoch=3;loadTopology(3,true)');answer(h.requests[2],report('fixture:2',1));await changed;
  assert.ok(panel.writes>writes);assert.match(panel.innerHTML,/revision: fixture:2/);
});

test('malformed quiet refresh does not retain preceding apparently current evidence',async()=>{
  const h=harness();
  const first=h.run('refreshEpoch=1;loadTopology(1,false)');answer(h.requests[0],report());await first;
  const bad=h.run('refreshEpoch=2;loadTopology(2,true)');answer(h.requests[1],{schema:'wrong'});await bad;
  assert.match(h.el('topology-evidence').innerHTML,/current health unknown/);
});
