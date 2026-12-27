// PR37-039: exact renderTopology function, isolated stub panel/time only.
// No actual dashboard bootstrap, requests, browser or timers are executed.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/assets/dashboard.js'),'utf8');
const start=source.indexOf('  function renderTopology(){');
const stop=source.indexOf('  async function refresh(',start);
assert.ok(start>=0&&stop>start);
const body=source.slice(start,stop);
const escLine=source.split('\n').find(line=>line.startsWith('  const esc ='));
const stampLine=source.split('\n').find(line=>line.startsWith('  const stamp ='));
function node(overrides={}) {
  return {id:'fixture-node',health_current:true,evidence:'native_health_http',health:'healthy',
    freshness:'current',evidence_age_seconds:1,freshness_ttl_seconds:30,
    source_revision:'fixture:1',last_observation_at:'2026-01-01T00:00:00Z',
    reachability:'reachable',...overrides};
}
function render(report,now=1000,received=1000) {
  const panel={innerHTML:'previous'};
  const sandbox={topologySample:report,topologyReceived:received,performance:{now:()=>now},
    $:()=>panel};
  vm.runInNewContext(escLine+'\n'+stampLine+'\n'+body+'\nrenderTopology();',sandbox,{timeout:1000});
  return panel.innerHTML;
}
function sample(n=node(),extra={}) { return {nodes:[n],edges:[],concerns:[],...extra}; }
function unknown(html) {assert.match(html,/health: unknown|current health unknown/);assert.doesNotMatch(html,/health: healthy/);}
test('valid current evidence displays revision and age',()=>{
  const html=render(sample());
  assert.match(html,/health: healthy/);
  assert.match(html,/revision: fixture:1/);
  assert.match(html,/age: <span data-topology-age="0">1s<\/span>/);
});
test('elapsed expiration is independent of refresh',()=>{
  const html=render(sample(),31000);
  unknown(html);assert.match(html,/observation expired/);
});
test('negative, NaN and infinite observation age cannot establish health',()=>{
  for(const age of [-1,NaN,Infinity,-Infinity]) unknown(render(sample(node({evidence_age_seconds:age}))));
});
test('invalid TTL cannot establish health',()=>{
  for(const ttl of [0,-1,NaN,Infinity,'30',null]) unknown(render(sample(node({freshness_ttl_seconds:ttl}))));
});
test('backward or invalid browser monotonic clock holds current health',()=>{
  for(const now of [999,NaN,Infinity]) unknown(render(sample(),now));
});
test('absent revision or timestamp cannot establish health',()=>{
  for(const invalid of [{source_revision:null},{source_revision:''},{last_observation_at:null},{last_observation_at:'bad'}]) unknown(render(sample(node(invalid))));
});
test('fixture or malformed classified health is not current',()=>{
  for(const invalid of [{evidence:'synthetic_fixture'},{health:'arbitrary'},{health_current:'true'}]) unknown(render(sample(node(invalid))));
});
test('malformed collections, null nodes and concerns hold safely',()=>{
  for(const extra of [{nodes:[null]},{nodes:{}},{edges:[null]},{concerns:{}},{concerns:[{node:'fixture-node',potential_dependents:4}]}]) unknown(render(sample(node(),extra)));
});
test('presentation escapes synthetic text and retains dependencies',()=>{
  const html=render(sample(node({id:'<synthetic>'}),{nodes:[node({id:'<synthetic>'}),node({id:'<dependency>',health_current:false,health:'unknown',freshness:'pending'})],edges:[{dependent:'<synthetic>',dependency:'<dependency>',source:'fixture'}]}));
  assert.match(html,/&lt;synthetic&gt;/);assert.match(html,/&lt;dependency&gt;/);assert.doesNotMatch(html,/<synthetic>/);
});

const ageStart=source.indexOf('  function refreshTopologyAge(){');
const ageStop=source.indexOf('  setInterval(refreshTopologyAge,1000);',ageStart);
assert.ok(ageStart>=0&&ageStop>ageStart);
function ageTick(report,now,received=1000) {
  const state={topologySample:report,topologyReceived:received,performance:{now:()=>now},$:()=>({}),
    renderTopology:()=>{state.rendered++;},rendered:0};
  vm.runInNewContext(source.slice(ageStart,ageStop)+'\nrefreshTopologyAge();refreshTopologyAge();',state,{timeout:1000});
  return state;
}
test('expiration tick demotes once without changing input receipt',()=>{
  const report=sample();
  const state=ageTick(report,31000);
  assert.equal(state.rendered,1);
  assert.equal(state.topologySample.nodes[0].freshness,'stale');
  assert.equal(report.nodes[0].health_current,true);
  assert.equal(report.nodes[0].health,'healthy');
  assert.equal(ageTick(report,1000).rendered,0);
});
test('invalid clock tick holds once until a new receipt',()=>{
  for(const now of [999,NaN,Infinity]) {
    const state=ageTick(sample(),now);
    assert.equal(state.rendered,1);
    assert.equal(state.topologySample.nodes[0].freshness,'unverified');
    assert.equal(state.topologySample.nodes[0].health,'unknown');
  }
});
test('malformed topology sample tick does not throw',()=>{
  for(const report of [null,{nodes:{}},{nodes:[null]}]) assert.equal(ageTick(report,1000).rendered,0);
});
