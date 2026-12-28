/* Pure view checks; never execute the app bootstrap or network handlers. */
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = readFileSync(path.join(__dirname, '../apps/master-system/web/assets/brain.js'), 'utf8');
const first = source.indexOf('  function renderMetrics(');
const last = source.indexOf('  function renderRules()', first);
assert.ok(first >= 0 && last > first);

const ids = ['m-cycles','m-feedback','m-rules','m-enabled','m-memories','m-active'];
function readMetrics({brain, logic, memory, fabric} = {}) {
  const output = new Map();
  const context = {brain,logic,memory,fabric,
    setMetric(id,value,tone='') { output.set(id,{value,tone}); }};
  vm.runInNewContext(source.slice(first,last)+'\nrenderMetrics();',context,{timeout:1000});
  assert.deepEqual([...output.keys()],ids);
  return output;
}

test('unavailable summaries are not represented as a known zero', () => {
  const output=readMetrics();
  for (const id of ids) assert.deepEqual(output.get(id),{value:'Unavailable',tone:''});
});

test('real zero is retained and does not imply activity', () => {
  const output=readMetrics({brain:{summary:{cycles:0,feedback:0}},
    logic:{summary:{rules:0,enabled:0}},memory:{summary:{active:0}},
    fabric:{totals:{active_fabrics:0}}});
  for (const id of ids) assert.deepEqual(output.get(id),{value:0,tone:''});
});

test('partial summaries retain valid counts without inventing missing ones', () => {
  const output=readMetrics({brain:{summary:{cycles:12}},logic:{summary:{enabled:7}},
    memory:null,fabric:{totals:{active_fabrics:2}}});
  assert.deepEqual(output.get('m-cycles'),{value:12,tone:''});
  assert.deepEqual(output.get('m-enabled'),{value:7,tone:'ok'});
  assert.deepEqual(output.get('m-active'),{value:2,tone:'ok'});
  for(const id of ['m-feedback','m-rules','m-memories'])
    assert.deepEqual(output.get(id),{value:'Unavailable',tone:''});
});

test('invalid counts display unavailable without success styling', () => {
  for(const value of [null,undefined,'4',[],{},true,NaN,Infinity,-1,1.5,Number.MAX_SAFE_INTEGER+1]){
    const output=readMetrics({brain:{summary:{cycles:value,feedback:value}},
      logic:{summary:{rules:value,enabled:value}},memory:{summary:{active:value}},
      fabric:{totals:{active_fabrics:value}}});
    for(const id of ids) assert.deepEqual(output.get(id),{value:'Unavailable',tone:''});
  }
});

test('failed current refresh clears stale metric tiles and timeline, not the stored data', async () => {
  const begin=source.indexOf('  async function refresh(');
  const end=source.indexOf('\n',begin);
  assert.ok(begin>=0&&end>begin);
  const output=new Map(), panel={innerHTML:'stale timeline'};
  const oldBrain={summary:{cycles:12,feedback:4}};
  const context={brain:oldBrain,logic:{summary:{rules:8,enabled:4}},memory:{summary:{active:3}},
    fabric:{totals:{active_fabrics:2}},refreshGeneration:0,
    req:async()=>{throw new Error('synthetic unavailable');},
    setMetric(id,value,tone=''){output.set(id,{value,tone});},
    $(id){return id==='decision-timeline-live'?panel:null;},
    renderDecisionTimeline(value){assert.equal(value,null);return 'hold';},
    setMessage(){},setStatus(value){context.status=value;}};
  await vm.runInNewContext(source.slice(first,last)+source.slice(begin,end)+'\nrefresh({quiet:true});',context,{timeout:1000});
  assert.equal(context.status,'OFFLINE');
  assert.equal(panel.innerHTML,'hold');
  assert.equal(context.brain,oldBrain);
  for(const id of ids)assert.deepEqual(output.get(id),{value:'Unavailable',tone:''});
});

test('an obsolete failed refresh does not overwrite a newer display', async () => {
  const begin=source.indexOf('  async function refresh(');
  const end=source.indexOf('\n',begin);
  const pending=[];
  const context={refreshGeneration:0,req:()=>new Promise((resolve,reject)=>pending.push(reject)),
    setMetric(){assert.fail('obsolete refresh touched a metric');},
    $(){assert.fail('obsolete refresh touched the timeline');},
    setStatus(){assert.fail('obsolete refresh changed status');},setMessage(){}};
  const run=vm.runInNewContext(source.slice(first,last)+source.slice(begin,end)+'\nrefresh({quiet:true});',context,{timeout:1000});
  context.refreshGeneration++;
  for(const reject of pending)reject(new Error('obsolete'));
  await run;
});
