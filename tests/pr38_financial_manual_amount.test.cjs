const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const test=require('node:test');
const source=readFileSync(path.join(__dirname,'../apps/master-system/web/assets/financial.js'),'utf8');
const cut=source.indexOf("  $('person-filter').onchange=");
const fixture=source.slice(0,cut)+"  globalThis.fixture={addTransaction,state};\n})();";
function make(){
 const nodes=new Map(),posts=[];
 const get=id=>{if(!nodes.has(id))nodes.set(id,{value:'',innerHTML:'',textContent:'',className:'',disabled:false});return nodes.get(id);};
 const account={account_id:'fixture-a',person_id:'fixture',currency:'USD',status:'active'};
 const data={ok:true,person_id:'fixture',summary:{accounts:1,transactions:0,active_obligations:0},accounts:[account],transactions:[],obligations:[]};
 const ctx={document:{getElementById:get},fetch:async(url,opts)=>{
    if(opts.method==='POST'){
      posts.push({url,body:JSON.parse(opts.body)});
      return {ok:true,json:async()=>({transaction:{transaction_id:'synthetic-receipt'}})};
    }
    return {ok:true,json:async()=>url==='/api/identity/state'?{ok:true,people:[{person_id:'fixture'}]}:data};
 }};
 vm.runInNewContext(fixture,ctx);ctx.fixture.state.financial=data;ctx.fixture.state.personId='fixture';
 get('txn-account').value='fixture-a';get('txn-currency').value='USD';get('txn-description').value='Synthetic';
 get('txn-date').value='2027-01-15T12:00';get('txn-type').value='purchase';get('txn-amount').value='0';
 return {get,posts,...ctx.fixture};
}
test('blank, scientific notation, fractional and unsafe amounts never submit',async()=>{
 for(const value of ['', ' ', '42\n', '1e3','1.2','9007199254740993','-9007199254740993']){
   const f=make();f.get('txn-amount').value=value;await f.addTransaction();
   assert.equal(f.posts.length,0,value);
 }
});
test('unavailable or mismatched selected account/currency is held',async()=>{
 for(const variant of ['account','currency','scope','closed','missing']){
   const f=make();
   if(variant==='account')f.get('txn-account').value='other-fixture';
   if(variant==='currency')f.get('txn-currency').value='EUR';
   if(variant==='scope')f.state.personId='other';
   if(variant==='closed')f.state.financial.accounts[0].status='closed';
   if(variant==='missing')f.state.financial=null;
   await f.addTransaction();assert.equal(f.posts.length,0,variant);
 }
});
test('explicit zero and signed safe integer submit exactly once in synthetic fixture',async()=>{
 for(const value of ['0','-42','9007199254740991']){
   const f=make();f.get('txn-amount').value=value;await f.addTransaction();
   assert.equal(f.posts.length,1);assert.equal(f.posts[0].body.amount_minor,Number(value));assert.equal(f.posts[0].body.currency,'USD');
 }
});
