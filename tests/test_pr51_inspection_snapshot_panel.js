// Exact live asset in a synthetic DOM with an explicitly provided fixture
// native response; never start a browser, issue real fetch or send mutations.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {normalize,bind}=require('../apps/master-system/web/assets/inspection-snapshot.js');
const receipt=()=> {
  const items=Array.from({length:100},(_,i)=>({status:i%2?'unknown':'blocked',priority:'normal'}));
  return {ok:true,schema:'MSC-MASTER-INSPECTION-1.0',lane:'tasks',redacted:true,read_only:true,
    refresh_performed:false,grants_authority:false,cross_page_snapshot:true,cross_request_continuation:false,
    snapshot_scope:'single_request',limit:20,offset:0,next_offset:null,count:100,total_count:5000,has_more:true,
    pagination_ceiling_reached:true,complete_scope_checked:false,items,
    snapshot_pages:Array.from({length:5},(_,i)=>({page:i+1,count:20,items:items.slice(i*20,i*20+20)}))};
};
function harness(){
  const ids=['inspection-snapshot','inspection-lane','inspection-load','inspection-status','inspection-rows','inspection-prev','inspection-next','inspection-position'];
  const elements=Object.fromEntries(ids.map(id=>[id,{textContent:'',children:[],disabled:false,
    replaceChildren(){this.children=[];},appendChild(item){this.children.push(item);}}]));
  const doc={getElementById:id=>elements[id],createElement:()=>({textContent:'',className:''})};
  elements['inspection-lane'].value='tasks';
  const requests=[];
  bind(doc,(url,opts)=>new Promise((resolve,reject)=>requests.push({url,opts,resolve,reject})));
  return {elements,requests,load:()=>elements['inspection-load'].onclick(),
    resolve:i=>requests[i].resolve({ok:true,json:async()=>receipt()})};
}

test('manual request, bounded visible page, complete clipped and unknown reporting',async()=>{
  const h=harness();assert.equal(h.requests.length,0);
  const pending=h.load();assert.equal(h.requests.length,1);
  assert.equal(h.requests[0].url,'/api/master/inspection?lane=tasks&limit=20&snapshot_pages=5');
  assert.equal(h.requests[0].opts.method,undefined);
  h.resolve(0);await pending;
  assert.equal(h.elements['inspection-rows'].children.length,20);
  assert.match(h.elements['inspection-status'].textContent,/Observed 100 of 5000/);
  assert.match(h.elements['inspection-status'].textContent,/Unknown fields in 50/);
  assert.match(h.elements['inspection-status'].textContent,/attention statuses in 50/);
  assert.match(h.elements['inspection-status'].textContent,/Additional rows unobserved/);
  for(let i=0;i<4;i++)h.elements['inspection-next'].onclick();
  assert.equal(h.elements['inspection-position'].textContent,'Page 5 of 5');
  assert.equal(h.elements['inspection-next'].disabled,true);
  assert.equal(h.requests.length,1);
});

test('changing lane clears display and stale response cannot replace scope',async()=>{
  const h=harness();const pending=h.load();
  h.elements['inspection-lane'].value='health';h.elements['inspection-lane'].onchange();
  h.resolve(0);await pending;
  assert.match(h.elements['inspection-status'].textContent,/Selection changed/);
  assert.equal(h.elements['inspection-rows'].children.length,0);
});

test('invalid contradictory receipt and non-redacted row held',()=>{
  for(const data of [({...receipt(),count:99}),({...receipt(),complete_scope_checked:true}),
                       ({...receipt(),grants_authority:true}),({...receipt(),snapshot_pages:[]})])
    assert.equal(normalize(data,'tasks'),null);
  const raw=receipt();raw.items[0].status='private value';
  assert.equal(normalize(raw,'tasks'),null);
  assert.equal(normalize(receipt(),'__proto__'),null);
});

test('native fixture projection renders at most twenty rows',async()=>{
  // When supplied by the scoped local benchmark, use the actual native
  // disposable SQLite response rather than the JS-only shape fixture.
  const file=process.env.MSC_CONTROL_CENTER_FIXTURE;
  const actual=file?JSON.parse(fs.readFileSync(file,'utf8')):receipt();
  const h=harness();const pending=h.load();
  const start=process.hrtime.bigint();
  h.requests[0].resolve({ok:true,json:async()=>actual});await pending;
  const elapsed=Number(process.hrtime.bigint()-start);
  assert.equal(h.elements['inspection-rows'].children.length,20);
  assert.match(h.elements['inspection-status'].textContent,/Observed 100 of 5000/);
  assert.equal(h.requests.length,1);
  console.log('Synthetic panel render: 20 rows, '+elapsed+' ns (stub DOM).');
});
