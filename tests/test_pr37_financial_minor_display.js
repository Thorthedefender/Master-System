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
