'use strict';
const assert=require('node:assert/strict');
const test=require('node:test');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/assets/technical-runs.js'),'utf8');

class Element {
  constructor(){this.children=[];this.textContent='';this.value='';}
  append(...items){this.children.push(...items);}
  replaceChildren(...items){this.children=items;}
}
const txt=e=>[e.textContent,...e.children.flatMap(txt)].join(' ');
const fixture=()=>({state:'active',total_steps:4,integrity_holds:0,
  counts:{completed:1,held:1,failed:1,pending:1},
  stage_counts:{artifact:{completed:1,held:1},entity:{failed:1,pending:1}},
  items:[
    {item_id:'one',ordinal:0,stage:'artifact',state:'completed',reason:'recorded',attempts:1},
    {item_id:'two',ordinal:0,stage:'artifact',state:'held',reason:'recorded',attempts:1},
    {item_id:'three',ordinal:1,stage:'entity',state:'failed',reason:'recorded',attempts:1},
    {item_id:'four',ordinal:1,stage:'entity',state:'pending',reason:'recorded',attempts:0}
  ]});
async function render(metrics,alerts={counts:{held:1}}){
  const ids=['tr-open','tr-metrics','tr-status','tr-token','tr-project','tr-id','tr-clear'];
  const elements=Object.fromEntries(ids.map(x=>[x,new Element()]));
  let requests=0;
  const ctx={document:{getElementById:id=>elements[id]??null,createElement:()=>new Element()},
    window:{addEventListener(){}},URLSearchParams,
    fetch:async (url,opts)=>{
      assert.equal(opts.method,undefined);
      requests++;
      return {ok:true,json:async()=>({ok:true,result:url.includes('/inventory?')?metrics:alerts})};
    }};
  vm.runInNewContext(source,ctx);
  elements['tr-project'].value='fixture-project';
  elements['tr-id'].value='fixture-run';
  elements['tr-token'].value='x'.repeat(32);
  await elements['tr-open'].onclick();
  assert.equal(requests,2);
  return {status:elements['tr-status'].textContent,body:txt(elements['tr-metrics'])};
}
const held=result=>{
  assert.doesNotMatch(result.status,/counts reconcile/);
  assert.match(result.status,/Counts unknown|count mismatch/i);
  assert.equal(result.body.trim(),'');
};
test('mixed outcomes remain separate and reconcile to checkpoint rows',async()=>{
  const result=await render(fixture());
  assert.match(result.status,/counts reconcile/);
  for(const state of ['completed','held','failed','pending'])assert.match(result.body,new RegExp(state+': 1'));
  assert.match(result.status,/host acceptance not established/);
});
test('equal totals but wrong global categories cannot reconcile',async()=>{
  const f=fixture();f.counts={completed:4};
  held(await render(f));
});
test('stage category swaps with equal totals cannot reconcile',async()=>{
  const f=fixture();f.stage_counts={artifact:{failed:1,pending:1},entity:{completed:1,held:1}};
  held(await render(f));
});
test('missing and duplicate checkpoint rows cannot reconcile',async()=>{
  const missing=fixture();missing.items.pop();held(await render(missing));
  const duplicate=fixture();duplicate.items[1]={...duplicate.items[1],item_id:duplicate.items[0].item_id,ordinal:duplicate.items[0].ordinal};
  held(await render(duplicate));
});
test('malformed numbers held even when totals cancel or equal',async()=>{
  for(const counts of [{completed:5,held:-1},{completed:0.5,held:3.5},{completed:'4'}]){
    const f=fixture();f.counts=counts;held(await render(f));
  }
  const f=fixture();f.integrity_holds=-1;held(await render(f));
});
test('empty complete result is not missing data or host acceptance',async()=>{
  const f=fixture();f.total_steps=0;f.counts={};f.stage_counts={};f.items=[];
  const result=await render(f,{counts:{}});
  assert.match(result.status,/0 steps · counts reconcile/);
  assert.match(result.status,/host acceptance not established/);
});
test('integrity holds cannot be mistaken for verified health',async()=>{
  const f=fixture();f.integrity_holds=1;
  const result=await render(f);
  assert.match(result.status,/integrity hold/i);
  assert.match(result.body,/Integrity holds: 1/);
});
