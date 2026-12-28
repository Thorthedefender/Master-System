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

const old='1'.repeat(40),target='2'.repeat(40),checkout='3'.repeat(40);
const observation={schema:'MSC-DEPLOYMENT-OBSERVATION-1.0',checkout_revision:checkout,approved_target_revision:target,
  recorded_deployed_revision:old,attempted_revision:target,recorded_rollback_revision:old,
  recorded_deployment_state:'ROLLED_BACK',checker_state:'CURRENT',actual_running_revision:null,
  actual_running_image:null,actual_runtime_verified:false,live_readiness:'unknown',grants_authority:false};
test('failed rollout renders recorded prior and approved target separately',async()=>{
  const h=harness({'/api/update/status':{ok:true,state_connected:true,status:'CURRENT',deployment_observation:observation}});
  await h.run('refresh()');
  const text=h.el('dashboard-deployment-overview').textContent;
  assert.ok(text.includes('Recorded deployed: '+old));
  assert.ok(text.includes('Approved target record: '+target));
  assert.ok(text.includes('Recorded checkout: '+checkout));
  assert.match(text,/record differs from target.*ROLLED_BACK/);
  assert.match(text,/Actual running revision, image and live readiness unknown/);
  assert.equal(h.el('node-updates').dataset.state,'degraded');
  assert.equal(h.calls.length,23);
  assert.ok(h.calls.every(c=>!c.opts.method));
});
test('legacy records, malformed claims and unavailable response never imply running state',async()=>{
  for(const input of [{ok:true,status:'CURRENT',runtime:{local_sha:target}},
    {ok:true,deployment_observation:{...observation,actual_running_revision:target}},
    {ok:true,deployment_observation:{...observation,grants_authority:true}}]){
    const h=harness({'/api/update/status':input});await h.run('refresh()');
    assert.match(h.el('dashboard-deployment-overview').textContent,/unavailable or refreshing/);
    assert.equal(h.el('node-updates').dataset.state,'degraded');
  }
});
test('stale record remains historical; new missing observation clears all displayed hashes',async()=>{
  const responses={'/api/update/status':{ok:true,deployment_observation:observation}};
  const h=harness(responses);await h.run('refresh()');
  h.setNow(32000);h.run('renderDeploymentOverview()');
  assert.match(h.el('dashboard-deployment-overview').textContent,/Historical response sample/);
  delete responses['/api/update/status'];await h.run('refresh()');
  assert.match(h.el('dashboard-deployment-overview').textContent,/unavailable or refreshing/);
  assert.ok(!h.el('dashboard-deployment-overview').textContent.includes(old));
});
test('read-only deployment overview in actual dashboard',()=>{
  const html=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/routes/master/dashboard/index.html'),'utf8');
  assert.match(html,/id="dashboard-deployment-overview"/);
  assert.match(html,/actual runtime unknown/);
});
