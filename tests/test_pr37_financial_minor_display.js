const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const test=require('node:test');
const source=readFileSync(path.join(__dirname,'../apps/master-system/web/assets/financial.js'),'utf8');
const end=source.indexOf("  async function addAccount(){");
assert.ok(end>0);
const isolated=source.slice(0,end)+"  globalThis.fixture={minor,render,state};\n})();";
function fixture(){
 const nodes=new Map();
 const get=id=>{if(!nodes.has(id))nodes.set(id,{innerHTML:'',textContent:'',className:'',value:''});return nodes.get(id);};
 const context={document:{getElementById:get}};
 vm.runInNewContext(isolated,context);
 return {...context.fixture,get};
}
test('known signed minor units and zero are formatted without scaling',()=>{
 const f=fixture();
 for(const value of [-125,0,125,Number.MAX_SAFE_INTEGER]){
  assert.equal(f.minor(value,'USD'),`USD ${value.toLocaleString()} minor units`);
 }
});
test('missing, boolean and coercible string amounts never masquerade as measured zero',()=>{
 const f=fixture();
 for(const value of [null,undefined,false,true,'','  ','0','42',[],{}])assert.equal(f.minor(value,'USD'),'—');
});
test('fractional, nonfinite and outside safe integer values are unavailable',()=>{
 const f=fixture();
 for(const value of [1.5,NaN,Infinity,-Infinity,Number.MAX_SAFE_INTEGER+1,-(Number.MAX_SAFE_INTEGER+1)])assert.equal(f.minor(value,'USD'),'—');
});
test('missing or malformed currency is unavailable rather than an unlabeled amount',()=>{
 const f=fixture();
 for(const currency of [null,undefined,'','usd','US','USDD','<x>'])assert.equal(f.minor(125,currency),'—');
});
test('no sign styling for unavailable or real zero, signed amounts retain styling',()=>{
 const f=fixture();
 f.state.financial={summary:{},accounts:[],obligations:[],transactions:[
  {description:'negative',amount_minor:-12,currency:'USD'},
  {description:'positive',amount_minor:12,currency:'USD'},
  {description:'zero',amount_minor:0,currency:'USD'},
  {description:'unknown',amount_minor:false,currency:'USD'},
  {description:'unknown currency',amount_minor:10,currency:''}
 ]};
 f.render();const html=f.get('transactions').innerHTML;
 assert.match(html,/negative<\/strong><span class="fin-money negative">USD/);
 assert.match(html,/positive<\/strong><span class="fin-money positive">USD/);
 assert.match(html,/zero<\/strong><span class="fin-money ">USD 0 minor units/);
 assert.match(html,/unknown<\/strong><span class="fin-money ">—/);
 assert.match(html,/unknown currency<\/strong><span class="fin-money ">—/);
});

function account(overrides={}){
 return {account_id:'fixture-a',person_id:'fixture',name:'Synthetic',account_type:'cash',currency:'USD',status:'active',
   latest_balance:null,...overrides};
}
function balance(overrides={}){
 return {balance_minor:42,currency:'USD',observed_at:'2027-01-01T09:00Z',source_ref:'fixture-ref',source_kind:'fixture',...overrides};
}
test('held balance status is not misrepresented as no observations',()=>{
 const f=fixture();
 f.state.financial={summary:{accounts:1,transactions:0,active_obligations:0},accounts:[account({latest_balance_status:'held_conflicting_observation'})],obligations:[],transactions:[]};
 f.render();assert.match(f.get('accounts').innerHTML,/conflicting observations/i);
 assert.doesNotMatch(f.get('accounts').innerHTML,/No balance snapshot yet/);
 assert.equal(f.get('m-balances').textContent,0);
});
test('held status suppresses even an accompanying balance and source',()=>{
 const f=fixture();
 f.state.financial={summary:{accounts:1,transactions:0,active_obligations:0},accounts:[account({latest_balance_status:'held_observation_time',latest_balance:balance({source_ref:'private-marker'})})],obligations:[],transactions:[]};
 f.render();assert.match(f.get('accounts').innerHTML,/time.*unavailable/i);
 assert.doesNotMatch(f.get('accounts').innerHTML,/private-marker|USD 42 minor units/);
 assert.equal(f.get('m-balances').textContent,0);
});
test('invalid amount and mismatched currency are not counted as displayed balances',()=>{
 const f=fixture();
 f.state.financial={summary:{accounts:2,transactions:0,active_obligations:0},accounts:[
   account({latest_balance_status:'recorded_observation',latest_balance:balance({balance_minor:Number.MAX_SAFE_INTEGER+1})}),
   account({account_id:'fixture-b',latest_balance_status:'recorded_observation',latest_balance:balance({currency:'EUR'})})],obligations:[],transactions:[]};
 f.render();assert.doesNotMatch(f.get('accounts').innerHTML,/EUR 42 minor units/);
 assert.equal(f.get('m-balances').textContent,0);
});
test('missing counts are unknown, observed zero is retained',()=>{
 const f=fixture();
 f.state.financial={summary:{transactions:0},accounts:[],obligations:[],transactions:[]};
 f.render();assert.equal(f.get('m-accounts').textContent,'—');
 assert.equal(f.get('m-transactions').textContent,0);
 assert.equal(f.get('m-obligations').textContent,'—');
});
test('zero is a valid observed balance and legacy response remains readable',()=>{
 const f=fixture();
 f.state.financial={summary:{accounts:2,transactions:0,active_obligations:0},accounts:[
   account({latest_balance_status:'recorded_observation',latest_balance:balance({balance_minor:0})}),
   account({account_id:'legacy-fixture',latest_balance:balance()})],obligations:[],transactions:[]};
 f.render();assert.match(f.get('accounts').innerHTML,/USD 0 minor units/);
 assert.match(f.get('accounts').innerHTML,/USD 42 minor units/);
 assert.equal(f.get('m-balances').textContent,2);
});
test('unknown status is unavailable and never echoed',()=>{
 const f=fixture();
 f.state.financial={summary:{accounts:1,transactions:0,active_obligations:0},accounts:[account({latest_balance_status:'private-marker',latest_balance:balance()})],obligations:[],transactions:[]};
 f.render();assert.doesNotMatch(f.get('accounts').innerHTML,/private-marker|USD 42 minor units/);
 assert.equal(f.get('m-balances').textContent,0);
});

function obligation(overrides={}){
 return {obligation_id:'ob-fixture',person_id:'fixture',status:'active',obligation_type:'bill',
  amount_minor:100,currency:'USD',next_due_at:'2027-01-15',source_kind:'fixture',source_ref:'ref-1',...overrides};
}
test('returned obligation summary separates currencies and exact known amounts',()=>{
 const f=fixture();f.state.financial={summary:{active_obligations:3},accounts:[],transactions:[],obligations:[
  obligation({amount_minor:Number.MAX_SAFE_INTEGER}),obligation({obligation_id:'ob-2',source_ref:'ref-2',amount_minor:4}),
  obligation({obligation_id:'ob-3',source_ref:'ref-3',amount_minor:3,currency:'EUR',obligation_type:'income'})]};
 f.render();const note=f.get('obligation-summary').textContent;
 assert.match(note,/USD.*9007199254740995/);assert.match(note,/EUR.*3/);
 assert.match(note,/returned/i);assert.match(note,/not.*forecast/i);
});
test('missing dates and duplicate sources are unknown not summed',()=>{
 const f=fixture();f.state.financial={summary:{active_obligations:3},accounts:[],transactions:[],obligations:[
  obligation(),obligation({obligation_id:'ob-2',next_due_at:'2027-02-15'}),
  obligation({obligation_id:'ob-3',source_ref:'ref-3',next_due_at:'2027-02-30'})]};
 f.render();const note=f.get('obligation-summary').textContent;
 assert.match(note,/3.*held/i);assert.doesNotMatch(note,/100 minor units/);
});
test('missing obligation response is not a known zero summary',()=>{
 const f=fixture();f.state.financial={summary:{},accounts:[],transactions:[]};f.render();
 assert.match(f.get('obligation-summary').textContent,/unavailable/i);
});
