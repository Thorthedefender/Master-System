// Actual native topology read delivery, renderer and interval tick in a
// synthetic VM/DOM fixture; never start application or issue real requests.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/assets/dashboard.js'),'utf8');
const render=source.slice(source.indexOf('  function renderTopology(){'),source.indexOf('  async function refresh('));
const tick=source.slice(source.indexOf('  function refreshTopologyAge(){'),source.indexOf('  setInterval(refreshTopologyAge,1000);'));
const helpers=source.split('\n').filter(l=>l.startsWith('  const esc =')||l.startsWith('  const stamp =')).join('\n');
const node=(overrides={})=>({id:'fixture',health_current:true,evidence:'native_health_http',health:'healthy',
    freshness:'current',evidence_age_seconds:1,freshness_ttl_seconds:30,
    source_revision:'test:1',last_observation_at:'2026-01-01T00:00:00Z',reachability:'reachable',...overrides});
const report=(n=node(),extra={})=>({schema:'MSC-MASTER-TOPOLOGY-1.0',nodes:[n],edges:[],concerns:[],...extra});
function harness(){
  const requests=[],age={dataset:{topologyAge:'0'},textContent:'1s'},open={dataset:{topologyNode:'fixture'}};
  const panel={writes:0,html:'',querySelectorAll(sel){
    if(sel==='[data-topology-age]')return [age];
    if(sel==='details[data-topology-node][open]')return [open];
    throw Error('Unexpected selector');
  },get innerHTML(){return this.html;},set innerHTML(v){this.html=v;this.writes++;}};
  let now=1000;
  const context={topologySample:null,topologyReceived:0,refreshEpoch:1,topologyOutstanding:0,
    performance:{now:()=>now},$:()=>panel,req:url=>new Promise((resolve,reject)=>requests.push({url,resolve,reject}))};
  vm.createContext(context);
  vm.runInContext(helpers+'\n'+render+'\n'+tick,context);
  return {context,panel,requests,age,setNow:x=>{now=x;},load:epoch=>vm.runInContext('loadTopology('+epoch+')',context),
    tick:()=>vm.runInContext('refreshTopologyAge()',context)};
}

test('actual refresh holds while waiting, then age advances without replacing DOM',async()=>{
  const h=harness();const pending=h.load(1);
  assert.match(h.panel.html,/current health unknown/);
  assert.equal(h.requests.length,1);assert.equal(h.requests[0].url,'/api/master/topology');
  h.requests[0].resolve(report());await pending;
  assert.match(h.panel.html,/health: healthy/);
  assert.match(h.panel.html,/revision: test:1/);
  const writes=h.panel.writes;
  h.setNow(3000);h.tick();assert.equal(h.age.textContent,'3s');
  assert.equal(h.panel.writes,writes);assert.equal(h.requests.length,1);
});

test('expiration demotes once and retains expanded drilldown',async()=>{
  const h=harness();const pending=h.load(1);h.requests[0].resolve(report());await pending;
  h.setNow(30000);h.tick();assert.match(h.panel.html,/health: unknown/);
  assert.match(h.panel.html,/observation expired/);
  assert.match(h.panel.html,/data-topology-node="fixture" open>/);
  const writes=h.panel.writes;
  h.tick();assert.equal(h.panel.writes,writes);assert.equal(h.requests.length,1);
});

test('slow response cannot restore old topology after newer failure',async()=>{
  const h=harness();const first=h.load(1);
  h.context.refreshEpoch=2;h.setNow(2000);const second=h.load(2);
  h.requests[1].reject(new Error('synthetic failure'));await second;
  h.requests[0].resolve(report());await first;
  assert.match(h.panel.html,/current health unknown/);
  assert.equal(h.context.topologySample,null);
});

test('long response time counted conservatively before showing current health',async()=>{
  const h=harness();const pending=h.load(1);
  h.setNow(32000);h.requests[0].resolve(report());await pending;
  assert.match(h.panel.html,/health: unknown/);
  assert.match(h.panel.html,/observation expired/);
});

test('orphan edge, contradictory concern and naive timestamp do not certify health',async()=>{
  const malformed=[report(node(),{edges:[{dependent:'fixture',dependency:'missing',source:'fixture'}]}),
    report(node(),{concerns:[{node:'fixture',reason:'a',potential_dependents:[]},{node:'fixture',reason:'b',potential_dependents:[]}]}),
    report(node({last_observation_at:'2026-01-01T00:00:00'}))];
  for(const data of malformed){
    const h=harness();const pending=h.load(1);h.requests[0].resolve(data);await pending;
    assert.match(h.panel.html,/health: unknown|current health unknown/);
    assert.doesNotMatch(h.panel.html,/health: healthy/);
  }
});
