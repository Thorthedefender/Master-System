/* Pure view checks; never execute the app bootstrap or network handlers. */
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = readFileSync(path.join(__dirname, '../apps/master-system/web/assets/brain.js'), 'utf8');
const first = source.indexOf('  function renderMetrics(){');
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
