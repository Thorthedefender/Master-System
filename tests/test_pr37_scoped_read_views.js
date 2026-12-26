const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const test=require('node:test');
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function fixture(name){
 const src=readFileSync(path.join(__dirname,'../apps/master-system/web/assets/'+name+'.js'),'utf8');
 const suffix=name==='financial'?'  async function addAccount(){':'  async function addEvent(){';
 const end=src.indexOf(suffix);assert.ok(end>0);
 const exportNames=name==='financial'?'state,refresh':'state,refresh,loadTimeline';
 const code=src.slice(0,end)+' globalThis.fixture={'+exportNames+'};\n})();';
 const nodes=new Map(),calls=[];
 const get=id=>{if(!nodes.has(id))nodes.set(id,{innerHTML:'',textContent:'',value:'',disabled:false,className:'',selectedOptions:[]});return nodes.get(id);};
 const context={document:{getElementById:get,querySelectorAll:()=>[]},fetch:(url,options)=>{
  assert.equal(options.method,undefined,'read-only fixture');
  return new Promise((resolve,reject)=>calls.push({url,ok:data=>resolve({ok:true,json:async()=>data}),fail:()=>reject(new Error('synthetic unavailable'))}));
 }};
 vm.runInNewContext(code,context);
 return {get,calls,...context.fixture};
}
const people={people:[{person_id:'a',display_name:'Fixture A'},{person_id:'b',display_name:'Fixture B'}]};
function financialData(id){
 return {summary:{accounts:1,transactions:1,active_obligations:0},accounts:[{account_id:'acct-'+id,person_id:id,name:'Account '+id,currency:'USD'}],obligations:[],transactions:[{description:'Transaction '+id,amount_minor:123,currency:'USD'}]};
}
async function startFinancial(f,id){
 f.state.personId=id;const i=f.calls.length,p=f.refresh();
 assert.equal(f.calls[i].url,'/api/identity/state');
 f.calls[i].ok(people);await tick();
 assert.equal(f.calls[i+1].url,'/api/financial/state?person_id='+id+'&limit=200');
 return {p,call:f.calls[i+1]};
}
test('financial current scope normal result',async()=>{
 const f=fixture('financial'),a=await startFinancial(f,'a');a.call.ok(financialData('a'));await a.p;
 assert.match(f.get('accounts').innerHTML,/Account a/);
});
test('financial new scope clears prior records and account choices even on failure',async()=>{
 const f=fixture('financial'),a=await startFinancial(f,'a');a.call.ok(financialData('a'));await a.p;
 const b=await startFinancial(f,'b');assert.doesNotMatch(f.get('accounts').innerHTML,/Account a/);assert.equal(f.get('txn-account').innerHTML,'');
 b.call.fail();await b.p;assert.equal(f.get('m-accounts').textContent,'—');assert.match(f.get('transactions').innerHTML,/scope unavailable/);
});
test('financial older success cannot overwrite newer scope or choices',async()=>{
 const f=fixture('financial'),a=await startFinancial(f,'a'),b=await startFinancial(f,'b');
 b.call.ok(financialData('b'));await b.p;a.call.ok(financialData('a'));await a.p;
 assert.match(f.get('accounts').innerHTML,/Account b/);assert.doesNotMatch(f.get('txn-account').innerHTML,/acct-a/);
});
test('financial older failure cannot unset current successful scope',async()=>{
 const f=fixture('financial'),a=await startFinancial(f,'a'),b=await startFinancial(f,'b');b.call.ok(financialData('b'));await b.p;
 a.call.fail();await a.p;assert.equal(f.get('status-pill').textContent,'LIVE');
});
test('financial superseded identity response cannot start a second scope read',async()=>{
 const f=fixture('financial');f.state.personId='a';const a=f.refresh();f.state.personId='b';const b=f.refresh();
 f.calls[1].ok(people);await tick();f.calls[2].ok(financialData('b'));await b;
 f.calls[0].ok(people);await tick();assert.equal(f.calls.length,3);await a;
});
const medSummary={summary:{},event_types:['fixture'],source_kinds:['manual']};
const medData=id=>({events:[{event_type:'fixture',title:'Synthetic Event '+id,data:{},status:'active',event_id:'event-'+id}],access_grants:[{grantee_person_id:'grantee-'+id,scope:'fixture',permissions:[],status:'active'}]});
function medicalFixture(){const f=fixture('medical');f.state.identity=people;f.get('grantee').value='other';return f;}
function startMedical(f,id){
 f.get('person').value=id;const i=f.calls.length,p=f.loadTimeline();
 assert.equal(f.calls[i].url,'/api/medical/timeline?person_id='+id+'&limit=500');
 return {p,call:f.calls[i]};
}
test('medical normal selected timeline uses matching records',async()=>{
 const f=medicalFixture(),a=startMedical(f,'a');a.call.ok(medData('a'));await a.p;assert.match(f.get('timeline').innerHTML,/Synthetic Event a/);
});
test('medical load and failure withhold older timeline and grants',async()=>{
 const f=medicalFixture(),a=startMedical(f,'a');a.call.ok(medData('a'));await a.p;const b=startMedical(f,'b');
 assert.doesNotMatch(f.get('timeline').innerHTML,/Synthetic Event a/);assert.doesNotMatch(f.get('grants').innerHTML,/grantee-a/);
 assert.equal(f.get('grant-access').disabled,true);assert.equal(f.get('add-event').disabled,true);
 b.call.fail();await b.p;assert.match(f.get('timeline').innerHTML,/timeline unavailable/);assert.equal(f.get('mode').textContent,'ERROR');
});
test('medical delayed older success cannot label another scope with prior records',async()=>{
 const f=medicalFixture(),a=startMedical(f,'a'),b=startMedical(f,'b');
 b.call.ok(medData('b'));await b.p;a.call.ok(medData('a'));await a.p;
 assert.match(f.get('timeline').innerHTML,/Synthetic Event b/);assert.doesNotMatch(f.get('grants').innerHTML,/grantee-a/);
});
test('medical delayed older failure does not unset current successful timeline',async()=>{
 const f=medicalFixture(),a=startMedical(f,'a'),b=startMedical(f,'b');
 b.call.ok(medData('b'));await b.p;a.call.fail();await a.p;
 assert.match(f.get('status').textContent,/Loaded medical timeline for b/);
});
test('medical refresh cannot report live after selected timeline failed',async()=>{
 const f=medicalFixture();const p=f.refresh();f.calls[0].ok(medSummary);f.calls[1].ok(people);await tick();assert.equal(f.calls.length,3);
 f.calls[2].fail();await p;assert.equal(f.get('mode').textContent,'ERROR');assert.match(f.get('status').textContent,/Timeline load failed/);
});
test('superseded medical overview refresh cannot issue another timeline read',async()=>{
 const f=medicalFixture();const p=f.refresh(),b=startMedical(f,'b');b.call.ok(medData('b'));await b.p;
 f.calls[0].ok(medSummary);f.calls[1].ok(people);await tick();
 assert.equal(f.calls.length,3);await p;
});
