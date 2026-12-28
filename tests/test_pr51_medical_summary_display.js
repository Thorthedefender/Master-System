const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const test=require('node:test');
const source=readFileSync(path.join(__dirname,'../apps/master-system/web/assets/medical.js'),'utf8');
const end=source.indexOf("  $('refresh').onclick=refresh;");
assert.ok(end>0);
const isolated=source.slice(0,end)+"  globalThis.fixture={refresh,loadTimeline};\n})();";
const fields=['m-events','m-active','m-people','m-attachments','m-grants','m-audit'];
const summary={events:12,active_events:9,people:3,attachments:4,access_grants:2,audit_events:14};
const data=s=>({summary:s,event_types:[],source_kinds:[]});
const people={people:[]};
function make(){
  const nodes=new Map(),calls=[];
  const get=id=>{if(!nodes.has(id))nodes.set(id,{textContent:'',innerHTML:'',value:'',disabled:false});return nodes.get(id)};
  const context={document:{getElementById:get,querySelectorAll:()=>[]},fetch:(url,options)=>{
    assert.equal(options.method,undefined,'synthetic read only');
    assert.ok(['/api/medical/state','/api/identity/state'].includes(url));
    return new Promise((resolve,reject)=>calls.push({url,resolve:value=>resolve({ok:true,json:async()=>value}),reject}));
  }};
  vm.runInNewContext(isolated,context);
  return {get,calls,...context.fixture};
}
const shown=f=>fields.map(k=>f.get(k).textContent);
const unknown=f=>assert.deepEqual(shown(f),fields.map(()=> '—'));
async function refresh(f,medical=data(summary),identity=people){
  const i=f.calls.length,p=f.refresh();
  assert.equal(f.calls[i].url,'/api/medical/state');
  assert.equal(f.calls[i+1].url,'/api/identity/state');
  f.calls[i].resolve(medical);f.calls[i+1].resolve(identity);await p;
}
test('complete synthetic summary displays exact numeric counts',async()=>{
  const f=make();await refresh(f);assert.deepEqual(shown(f),Object.values(summary));
});
test('explicit complete empty summary preserves actual zeros',async()=>{
  const f=make();await refresh(f,data(Object.fromEntries(Object.keys(summary).map(k=>[k,0]))));
  assert.deepEqual(shown(f),fields.map(()=>0));
});
test('missing summary is unavailable, not six zeros',async()=>{
  const f=make();await refresh(f,data(undefined));unknown(f);
});
test('partial summary is unavailable, not partially fabricated',async()=>{
  const f=make();await refresh(f,data({events:12}));unknown(f);
});
test('invalid count types, negatives, fractions and unsafe integers are withheld',async()=>{
  for(const value of ['12',null,-1,1.5,Number.MAX_SAFE_INTEGER+1]){
    const f=make();await refresh(f,data({...summary,events:value}));unknown(f);
  }
});
test('impossible active or person counts do not display as valid',async()=>{
  for(const bad of [{active_events:13},{people:13}]){
    const f=make();await refresh(f,data({...summary,...bad}));unknown(f);
  }
});
test('refresh immediately removes preceding summary counts',async()=>{
  const f=make();await refresh(f);const p=f.refresh();unknown(f);
  f.calls[2].resolve(data(summary));f.calls[3].resolve(people);await p;
});
test('failed medical refresh does not retain previous snapshot as current',async()=>{
  const f=make();await refresh(f);const p=f.refresh();
  f.calls[2].reject(new Error('synthetic failure'));f.calls[3].resolve(people);await p;
  unknown(f);assert.equal(f.get('mode').textContent,'ERROR');
});
test('failed identity companion read does not retain old aggregate',async()=>{
  const f=make();await refresh(f);const p=f.refresh();
  f.calls[2].resolve(data(summary));f.calls[3].reject(new Error('synthetic failure'));await p;
  unknown(f);assert.equal(f.get('mode').textContent,'ERROR');
});
test('older failed refresh cannot remove a newer successful summary',async()=>{
  const f=make(),a=f.refresh(),b=f.refresh();
  f.calls[2].resolve(data(summary));f.calls[3].resolve(people);await b;
  f.calls[0].reject(new Error('synthetic stale'));f.calls[1].resolve(people);await a;
  assert.deepEqual(shown(f),Object.values(summary));assert.equal(f.get('mode').textContent,'LIVE · PRIVATE');
});
test('older successful response cannot replace newer unavailable summary',async()=>{
  const f=make(),a=f.refresh(),b=f.refresh();
  f.calls[2].reject(new Error('synthetic failure'));f.calls[3].resolve(people);await b;
  f.calls[0].resolve(data(summary));f.calls[1].resolve(people);await a;
  unknown(f);assert.equal(f.get('mode').textContent,'ERROR');
});
test('summary label identifies aggregate scope and missing values',()=>{
  const html=readFileSync(path.join(__dirname,'../apps/master-system/web/routes/master/medical/index.html'),'utf8');
  assert.match(html,/Aggregate medical counts from the latest completed summary refresh/);
  assert.match(html,/— means unavailable/);
});
