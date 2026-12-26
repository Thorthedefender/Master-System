'use strict';
const assert=require('node:assert/strict');
const test=require('node:test');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/assets/technical-events.js'),'utf8');
const base=()=>({
 schema:'MSC-FABRIC-EVENT-1.0',read_only:true,external_effects_measured:false,
 window_start:'2026-12-26T00:00:00.000000+00:00',window_end:'2026-12-27T00:00:00.000000+00:00',
 logical_events:10,physical_occurrence_receipts:15,duplicate_occurrences:5,useful_state_transitions:8,
 duplicate_per_logical_event:.5,authorized_consumer_backlog:4,held_loops:0,alert_conditions:1,
 lag_samples:4,lag_total:4,lag_truncated:false,lag_p50_seconds:2,lag_p95_seconds:5,oldest_unresolved_seconds:5,
});
function fixture(){
 const nodes=new Map(),calls=[],events={};
 const create=()=>({textContent:'',value:'',children:[],append(...children){this.children.push(...children);},replaceChildren(){this.children=[];}});
 const get=id=>{if(!nodes.has(id))nodes.set(id,create());return nodes.get(id);};
 const context={URLSearchParams,document:{getElementById:get,createElement:create},
  window:{addEventListener(name,fn){events[name]=fn;}},
  fetch:(url,options)=>{
    assert.match(url,/^\/api\/identity\/enrollment\/events\/metrics\?project=fixture/);
    assert.equal(options.method,undefined);
    return new Promise(resolve=>calls.push({resolve:value=>resolve({ok:true,json:async()=>value})}));
  }};
 vm.runInNewContext(source,context);
 function start(){get('te-project').value='fixture';get('te-token').value='x'.repeat(32);return get('te-open').onclick();}
 const metrics=()=>Object.fromEntries(get('te-metrics').children.map(r=>[r.children[0].textContent.slice(0,-2),r.children[1].textContent]));
 async function open(value){const p=start();calls.at(-1).resolve({ok:true,result:value});await p;return metrics();}
 return {get,calls,start,open,metrics,events};
}
test('valid complete snapshot renders original numeric metrics including zero',async()=>{
 const f=fixture(),m=await f.open(base());assert.equal(m['Logical events'],'10');assert.equal(m['Held loops'],'0');
 assert.equal(m['p95 lag (seconds)'],'5');assert.equal(m['Duplicate occurrences per logical event'],'0.5');
});
test('negative, fractional, unsafe or string count is withheld',async()=>{
 for(const bad of [-1,1.5,Number.MAX_SAFE_INTEGER+1,'10']){
   const f=fixture(),m=await f.open({...base(),physical_occurrence_receipts:bad});
   assert.equal(m['Physical occurrence receipts'],'Unavailable');
 }
});
test('unknown logical count does not render misleading metrics as a valid snapshot',async()=>{
 const f=fixture();await f.open({...base(),logical_events:null});
 assert.deepEqual(f.metrics(),{});assert.match(f.get('te-status').textContent,/Counts unknown/);
});
test('impossible useful transitions withheld independently',async()=>{
 const f=fixture(),m=await f.open({...base(),useful_state_transitions:11});
 assert.equal(m['Useful state transitions'],'Unavailable');assert.equal(m['Logical events'],'10');
});
test('ratio without matching denominator or numerator withheld',async()=>{
 for(const changes of [{logical_events:0},{duplicate_occurrences:16},{duplicate_per_logical_event:2},{duplicate_per_logical_event:'0.5'}]){
   const f=fixture(),m=await f.open({...base(),...changes});
   assert.equal(m['Duplicate occurrences per logical event'],'Unavailable');
 }
});
test('complete empty sample is not zero latency',async()=>{
 const f=fixture(),m=await f.open({...base(),lag_samples:0,lag_total:0,lag_p50_seconds:0,lag_p95_seconds:0,oldest_unresolved_seconds:0});
 assert.equal(m['p50 lag (seconds)'],'Unavailable');assert.equal(m['p95 lag (seconds)'],'Unavailable');
 assert.equal(m['Oldest unresolved (seconds)'],'Unavailable');
});
test('sample cap cannot display contradictory quantiles',async()=>{
 const f=fixture(),m=await f.open({...base(),lag_samples:10000,lag_total:10001,lag_truncated:true,lag_p50_seconds:2,lag_p95_seconds:5});
 assert.equal(m['p50 lag (seconds)'],'Unavailable');assert.equal(m['p95 lag (seconds)'],'Unavailable');
 assert.match(m['Quantile status'],/Sample cap reached/);assert.equal(m['Oldest unresolved (seconds)'],'5');
});
test('missing or contradictory sample metadata withholds quantiles',async()=>{
 for(const changes of [{lag_total:undefined},{lag_truncated:false,lag_total:5},{lag_truncated:true,lag_total:4},{lag_samples:10001,lag_total:10001}]){
  const f=fixture(),m=await f.open({...base(),...changes});
  assert.equal(m['p95 lag (seconds)'],'Unavailable');assert.equal(m['Quantile status'],'Sample coverage unavailable');
 }
});
test('negative, reversed or impossible percentiles withheld',async()=>{
 for(const changes of [{lag_p50_seconds:-1},{lag_p50_seconds:6},{lag_p95_seconds:6},{lag_p95_seconds:'5'}]){
  const f=fixture(),m=await f.open({...base(),...changes});
  assert.equal(m['p50 lag (seconds)'],'Unavailable');assert.equal(m['p95 lag (seconds)'],'Unavailable');
 }
});
test('valid complete lag coverage explicitly identified and real zero retained',async()=>{
 const f=fixture(),m=await f.open({...base(),lag_p50_seconds:0,lag_p95_seconds:0,oldest_unresolved_seconds:0});
 assert.equal(m['p95 lag (seconds)'],'0');assert.equal(m['Lag samples'],'4 / 4');
 assert.equal(m['External effects'],'Not measured');
});
test('invalid UTC window or snapshot flags not displayed as authorized metrics',async()=>{
 for(const changes of [{window_end:'not a date'},{window_start:'2026-02-30T00:00:00.000000+00:00'},
  {window_end:'2026-12-25T00:00:00.000000+00:00'},{schema:'unknown'},{read_only:false},{external_effects_measured:true}]){
   const f=fixture();await f.open({...base(),...changes});assert.deepEqual(f.metrics(),{});
   assert.match(f.get('te-status').textContent,/Counts unknown/);
 }
});
test('clearing prior read invalidates late response',async()=>{
 const f=fixture(),p=f.start();f.get('te-clear').onclick();f.calls[0].resolve({ok:true,result:base()});
 await p;assert.deepEqual(f.metrics(),{});assert.match(f.get('te-status').textContent,/Counts unknown/);
});
test('newer response remains selected after late older result',async()=>{
 const f=fixture(),a=f.start(),b=f.start();f.calls[1].resolve({ok:true,result:base()});await b;
 f.calls[0].resolve({ok:true,result:{...base(),logical_events:99}});await a;
 assert.equal(f.metrics()['Logical events'],'10');
});
