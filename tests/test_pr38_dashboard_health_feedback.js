const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/assets/dashboard.js'),'utf8');
const html=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/routes/master/dashboard/index.html'),'utf8');
const body=source.slice(source.indexOf('  const $'),source.indexOf('  setInterval(refreshTopologyAge,1000);'));
function harness(){
  const elements=new Map(),requests=[],timers=new Map();
  let now=1000,id=0;
  const el=id=>{
    if(!elements.has(id))elements.set(id,{textContent:'',innerHTML:'',className:'',dataset:{},attributes:{},
       setAttribute(k,v){this.attributes[k]=v;},querySelector(sel){return el(id+sel);},querySelectorAll(){return [];}});
    return elements.get(id);
  };
  const sandbox={document:{getElementById:el},performance:{now:()=>now},AbortController,
    setTimeout(fn,ms){const k=++id;timers.set(k,{fn,ms});return k;},clearTimeout(k){timers.delete(k);},
    fetch(url,opts){
      if(opts?.method==='POST')return new Promise((resolve,reject)=>requests.push({url,opts,resolve,reject}));
      requests.push({url,opts});
      return Promise.resolve({ok:true,json:async()=>({ok:true})});
    }};
  vm.createContext(sandbox);vm.runInContext(body,sandbox);
  return {el,requests,timers,run:code=>vm.runInContext(code,sandbox),setNow:t=>{now=t;}};
}
const response=(x,ok=true)=>({ok,json:async()=>x});
const flush=()=>new Promise(resolve=>setImmediate(resolve));
const report=overall=>({overall,run:{id:'fixture-run',status:overall},checks:[{run_id:'fixture-run',status:overall==='healthy'?'pass':overall==='degraded'?'warn':'fail'}]});

test('run health feedback beside action and duplicate click held',async()=>{
  const h=harness(),first=h.run('runHealth()');
  assert.equal(h.el('health').disabled,true);
  assert.equal(h.el('health').attributes['aria-busy'],'true');
  assert.match(h.el('health-result').textContent,/Checking Master health/);
  await h.run('runHealth()');
  assert.equal(h.requests.filter(x=>x.opts?.method==='POST').length,1);
  h.requests[0].resolve(response(report('healthy')));
  await first;await flush();
  assert.equal(h.el('health').disabled,false);
  assert.equal(h.el('health-result').dataset.state,'reported');
  assert.match(h.el('health-result').textContent,/reported HEALTHY · 1 checks/);
  assert.match(h.el('health-result').textContent,/not a whole-system/);
  assert.equal(h.timers.size,0);
  await h.run('refresh()');
  assert.match(h.el('health-result').textContent,/reported HEALTHY/);
});
test('actual failed and degraded reports distinguished from response errors',async()=>{
  for(const [overall,state] of [['failed','failed'],['degraded','review']]){
    const h=harness(),p=h.run('runHealth()');
    h.requests[0].resolve(response(report(overall)));
    await p;await flush();
    assert.equal(h.el('health-result').dataset.state,state);
    assert.match(h.el('health-result').textContent,new RegExp(overall.toUpperCase()));
  }
  for(const x of [{},{overall:'healthy'},{overall:'unknown',checks:[{}]},{ok:false,...report('healthy')},{...report('healthy'),checks:[{run_id:'other',status:'pass'}]},{...report('healthy'),checks:[{run_id:'fixture-run',status:'fail'}]}]){
    const h=harness(),p=h.run('runHealth()');h.requests[0].resolve(response(x));await p;
    assert.equal(h.el('health-result').dataset.state,'unknown');
    assert.doesNotMatch(h.el('health-result').textContent,/reported HEALTHY/);
  }
});
test('timeout bounds waiting and ignores late response',async()=>{
  const h=harness(),p=h.run('runHealth()');
  const timer=[...h.timers.values()][0];assert.equal(timer.ms,20000);
  timer.fn();await p;
  assert.equal(h.requests[0].opts.signal.aborted,true);
  assert.equal(h.el('health').disabled,false);
  assert.match(h.el('health-result').textContent,/timed out; server outcome unknown/);
  h.requests[0].resolve(response(report('healthy')));await flush();
  assert.match(h.el('health-result').textContent,/timed out/);
  assert.equal(h.requests.filter(x=>x.opts?.method==='POST').length,1);
});
test('network or invalid JSON errors do not echo raw details',async()=>{
  for(const type of ['http','json','reject']){
    const h=harness(),p=h.run('runHealth()');
    if(type==='http')h.requests[0].resolve(response({detail:'private-marker'},false));
    if(type==='json')h.requests[0].resolve({ok:true,json:async()=>{throw Error('private-marker');}});
    if(type==='reject')h.requests[0].reject(Error('private-marker'));
    await p;
    assert.match(h.el('health-result').textContent,/outcome unknown/);
    assert.doesNotMatch(h.el('health-result').textContent,/private-marker/);
  }
});
test('response and review labels distinct; stale cards demoted without changing connector',async()=>{
  const h=harness();await h.run('refresh()');
  assert.equal(h.el('overall').dataset.state,'observed');
  assert.equal(h.el('node-master[data-role="state"]').textContent,'RESPONDING');
  h.run("setNode('node-people',pendingState(2),'fixture pending')");
  assert.equal(h.el('node-people[data-role="state"]').textContent,'REVIEW NEEDED');
  h.el('node-connector').dataset.state='trusted';
  h.setNow(32000);h.run('renderSourceEvidence()');
  assert.equal(h.el('overall').dataset.state,'stale');
  assert.equal(h.el('node-master[data-role="state"]').textContent,'STALE RESPONSE');
  assert.equal(h.el('node-connector').dataset.state,'trusted');
});
test('native summary separates verified healthy/unhealthy from unknown and expiration',()=>{
  const h=harness();
  h.run(`topologyReceived=1000;topologySample={schema:'MSC-MASTER-TOPOLOGY-1.0',nodes:[
    {id:'a',evidence:'native_health_http',health_current:true,health:'healthy',freshness:'current',source_revision:'fixture',last_observation_at:'2027-01-01T00:00:00Z',evidence_age_seconds:1,freshness_ttl_seconds:30},
    {id:'b',evidence:'native_health_http',health_current:true,health:'unhealthy',freshness:'current',source_revision:'fixture',last_observation_at:'2027-01-01T00:00:00Z',evidence_age_seconds:1,freshness_ttl_seconds:30},
    {id:'c',freshness:'unknown'}],edges:[],concerns:[]};renderTopology()`);
  assert.match(h.el('native-health-summary').textContent,/1 verified healthy · 1 verified unhealthy · 1 unknown/);
  h.setNow(32000);h.run('refreshTopologyAge()');
  assert.match(h.el('native-health-summary').textContent,/0 verified healthy · 0 verified unhealthy · 3 unknown/);
});
test('HTML health status is adjacent and accessible',()=>{
  assert.match(html,/id="health"[^>]*aria-describedby="health-result"/);
  assert.match(html,/id="health-result" role="status" aria-live="polite"/);
  assert.ok(html.indexOf('id="health-result"')<html.indexOf('id="topology-evidence"'));
});
