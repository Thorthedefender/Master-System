const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const test=require('node:test');
const source=readFileSync(path.join(__dirname,'../apps/master-system/web/assets/financial.js'),'utf8');
const cut=source.indexOf("  async function addAccount(){");
const fixture=source.slice(0,cut)+"  globalThis.fixture={refresh,state};\n})();";
const identity={ok:true,people:[{person_id:'a',display_name:'Fixture A'},{person_id:'b',display_name:'Fixture B'}]};
const data=id=>({ok:true,person_id:id,summary:{accounts:1,transactions:1,active_obligations:1},
 accounts:[{account_id:'acct-'+id,person_id:id,name:'Account '+id,currency:'USD',latest_balance:null}],
 transactions:[{transaction_id:'txn-'+id,account_id:'acct-'+id,person_id:id,description:'Transaction '+id,currency:'USD',amount_minor:12}],
 obligations:[{obligation_id:'ob-'+id,person_id:id,payee:'Payee '+id,currency:'USD',amount_minor:1}]});
const tick=()=>new Promise(r=>setImmediate(r));
function make(){
 const nodes=new Map(),calls=[];
 const get=id=>{if(!nodes.has(id))nodes.set(id,{innerHTML:'',textContent:'',className:'',value:''});return nodes.get(id);};
 const context={document:{getElementById:get},fetch:(url,opts)=>{
   assert.equal(opts.method,undefined);
   return new Promise((resolve,reject)=>calls.push({url,reply:payload=>resolve({ok:true,json:async()=>payload}),fail:status=>resolve({ok:false,status,json:async()=>({detail:'private-fixture-marker'})}),reject}));
 }};
 vm.runInNewContext(fixture,context);return {get,calls,...context.fixture};
}
async function start(f,id){
 f.state.personId=id;const n=f.calls.length,pending=f.refresh();
 f.calls[n].reply(identity);await tick();
 return {pending,call:f.calls[n+1]};
}
test('valid selected financial scope displays records and counts',async()=>{
 const f=make(),a=await start(f,'a');a.call.reply(data('a'));await a.pending;
 assert.equal(f.get('status-pill').textContent,'LIVE');assert.match(f.get('transactions').innerHTML,/Transaction a/);
 assert.equal(f.get('m-transactions').textContent,1);
});
test('wrong selected scope and wrong row scope are held',async()=>{
 for(const variant of ['envelope','transaction','obligation','account','balance']){
  const f=make(),a=await start(f,'a'),value=data('a');
  if(variant==='envelope')value.person_id='b';
  if(variant==='transaction')value.transactions[0].person_id='b';
  if(variant==='obligation')value.obligations[0].person_id='b';
  if(variant==='account')value.accounts[0].person_id='b';
  if(variant==='balance')value.accounts[0].latest_balance={account_id:'acct-b',balance_minor:42,currency:'USD',source_ref:'private-fixture-marker'};
  a.call.reply(value);await a.pending;
  assert.equal(f.get('status-pill').textContent,'ERROR',variant);
  assert.doesNotMatch(f.get('accounts').innerHTML,/Account a|private-fixture-marker/);
  assert.equal(f.get('txn-account').innerHTML,'');
 }
});
test('malformed summary, missing rows and duplicate IDs cannot be live',async()=>{
 for(const variant of ['summary','list','duplicate','oversized']){
  const f=make(),a=await start(f,'a'),value=data('a');
  if(variant==='summary')value.summary.transactions=0;
  if(variant==='list')delete value.transactions;
  if(variant==='duplicate'){value.accounts.push({...value.accounts[0]});value.summary.accounts=2;}
  if(variant==='oversized'){value.transactions=Array.from({length:201},(_,i)=>({...value.transactions[0],transaction_id:'txn-'+i}));value.summary.transactions=201;}
  a.call.reply(value);await a.pending;assert.equal(f.get('status-pill').textContent,'ERROR',variant);
  assert.equal(f.get('m-accounts').textContent,'—');
 }
});
test('expired session holds stale identity and financial rows',async()=>{
 const f=make(),a=await start(f,'a');a.call.reply(data('a'));await a.pending;
 const pending=f.refresh();f.calls[2].fail(401);await pending;
 assert.equal(f.get('status-pill').textContent,'SESSION REQUIRED');
 assert.doesNotMatch(f.get('person-filter').innerHTML,/Fixture A|Fixture B/);
 assert.doesNotMatch(f.get('message').textContent,/private-fixture-marker/);
 assert.equal(f.get('txn-account').innerHTML,'');
});
test('older scoped response cannot replace newer scope',async()=>{
 const f=make(),a=await start(f,'a'),b=await start(f,'b');b.call.reply(data('b'));await b.pending;
 a.call.reply(data('a'));await a.pending;assert.match(f.get('transactions').innerHTML,/Transaction b/);
 assert.doesNotMatch(f.get('transactions').innerHTML,/Transaction a/);
});
test('all-person empty state retains genuine zero',async()=>{
 const f=make(),a=await start(f,'');a.call.reply({ok:true,person_id:null,summary:{accounts:0,transactions:0,active_obligations:0},accounts:[],transactions:[],obligations:[]});await a.pending;
 assert.equal(f.get('status-pill').textContent,'LIVE');assert.equal(f.get('m-accounts').textContent,0);
});
test('incomplete identity state stops the next read',async()=>{
 const f=make(),pending=f.refresh();f.calls[0].reply({ok:true});await pending;
 assert.equal(f.calls.length,1);assert.equal(f.get('status-pill').textContent,'ERROR');
 assert.equal(f.get('m-accounts').textContent,'—');
});
test('scope denial and transport errors do not echo raw detail',async()=>{
 for(const status of [403,0]){
  const f=make(),a=await start(f,'a');
  if(status)a.call.fail(status);else a.call.reject(Error('private-fixture-marker'));
  await a.pending;assert.equal(f.get('status-pill').textContent,status?'ACCESS HELD':'ERROR');
  assert.doesNotMatch(f.get('message').textContent,/private-fixture-marker/);
 }
});
