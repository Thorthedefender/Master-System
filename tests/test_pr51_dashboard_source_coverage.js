// Actual dashboard refresh/render functions in synthetic DOM and response
// fixtures, without bootstrap, native service, real browser or network.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/assets/dashboard.js'),'utf8');
const body=source.slice(source.indexOf('  const $'),source.indexOf('  setInterval(refreshTopologyAge,1000);'));
function harness(responses={}){
  const elements=new Map(),calls=[];
  const element=id=>{
    if(!elements.has(id))elements.set(id,{textContent:'',innerHTML:'',className:'',dataset:{},
      querySelector(sel){return element(id+sel);},querySelectorAll(){return [];}});
    return elements.get(id);
  };
  let now=1000;
  const sandbox={document:{getElementById:element},performance:{now:()=>now},
    fetch:async (url,opts)=>{
      calls.push({url,opts});
      if(!Object.hasOwn(responses,url))throw Error('fixture unavailable');
      return {ok:true,json:async()=>responses[url]};
    }};
  vm.createContext(sandbox);
  vm.runInContext(body,sandbox);
  return {element,calls,setNow:t=>{now=t;},refresh:()=>vm.runInContext('refresh()',sandbox),age:()=>vm.runInContext('renderSourceEvidence()',sandbox)};
}
const partial={
  '/api/master/status':{ok:true,current_version:'fixture',route_count:2},
  '/api/master/health':{ok:false},
  '/api/ingest/summary':{ok:true,queue:{artifacts_active_review_required:4,artifacts_active_quarantine:0,jobs_total:5}},
  '/api/ingest/ready?limit=100':{envelopes:[]},
  '/api/ingest/adapters':{adapters:[{adapter_id:'fixture',configured:false,domains:[]}]},
  '/api/ingest/deliveries?limit=100':{deliveries:[{status:'DELIVERED'},{status:'FAILED'}]},
  '/api/learning/state?limit=20':{summary:{pending:1,sources:2,observations:3,approved:0}}
};
test('partial actual dashboard refresh preserves valid counts and unknown missing sources',async()=>{
  const h=harness(partial);await h.refresh();
  assert.equal(h.element('review-count').textContent,4);
  assert.equal(h.element('ready-count').textContent,0);
  assert.equal(h.element('adapter-count').textContent,'0/1');
  assert.equal(h.element('receipt-count').textContent,'unknown');
  assert.equal(h.element('overall').textContent,'PARTIAL RESPONSE');
  assert.match(h.element('attention').innerHTML,/Partial source evidence/);
  assert.match(h.element('attention').innerHTML,/4 staged artifacts/);
  assert.match(h.element('attention').innerHTML,/1 recorded handoff attempt failed/);
  assert.match(h.element('dashboard-source-evidence').textContent,/Master health: unavailable\/unknown/);
  assert.match(h.element('dashboard-source-evidence').textContent,/Master status: response observed; source health unverified/);
  assert.equal(h.calls.length,23); // 22 fixed status lanes + existing topology read.
  assert.ok(h.calls.every(c=>!c.opts.method));
});

test('malformed numeric or list data cannot become zero or healthy',async()=>{
  const h=harness({...partial,'/api/ingest/summary':{queue:{artifacts_active_review_required:'0',artifacts_active_quarantine:false}},
    '/api/ingest/ready?limit=100':{envelopes:[null]},
    '/api/ingest/adapters':{adapters:[{configured:'false'}]},
    '/api/sandbox/summary':{receipts_total:-1,people_seen:1.5}});
  await h.refresh();
  for(const id of ['review-count','ready-count','adapter-count','receipt-count'])assert.equal(h.element(id).textContent,'unknown');
  assert.match(h.element('attention').innerHTML,/Partial source evidence/);
  assert.match(h.element('adapters').innerHTML,/Adapter status unavailable/);
});

test('truly observed zero distinct from unavailable and stale samples',async()=>{
  const h=harness({...partial,'/api/sandbox/summary':{receipts_total:0,people_seen:0},
    '/api/ingest/summary':{queue:{artifacts_active_review_required:0,artifacts_active_quarantine:0,jobs_total:0}}});
  await h.refresh();
  assert.equal(h.element('receipt-count').textContent,0);
  assert.equal(h.element('review-count').textContent,0);
  h.setNow(31000);h.age();
  assert.match(h.element('dashboard-source-evidence').textContent,/STALE SAMPLE/);
  assert.equal(h.element('overall').textContent,'STALE RESPONSE');
  assert.equal(h.element('system-state').textContent,'STALE');
});

test('all unavailable sources cannot report no attention or connected health',async()=>{
  const h=harness();await h.refresh();
  assert.match(h.element('attention').innerHTML,/Partial source evidence/);
  assert.doesNotMatch(h.element('attention').innerHTML,/No attention items observed/);
  assert.equal(h.element('overall').textContent,'UNAVAILABLE');
  assert.equal(h.element('receipt-count').textContent,'unknown');
  assert.equal(h.element('event-count').textContent,'unknown');
});

test('dashboard HTML no longer makes duplicate optimistic inline status requests',()=>{
  const html=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/routes/master/dashboard/index.html'),'utf8');
  assert.doesNotMatch(html,/Promise\.all\(\[/);
  assert.match(html,/id="dashboard-source-evidence"/);
  assert.match(html,/src="\/assets\/dashboard\.js"/);
});
